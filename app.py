"""Start the web UI:  python app.py   (then open http://127.0.0.1:8000)

Options:
  --reload          dev mode: restart when code changes
  --no-browser      don't open the browser
  --port N          listen on another port (default 8000)
  --parent-pid PID  exit when that process ends (the desktop app runs the engine this way, so it never outlives
                    the app, even if the app crashes)
"""
import argparse
import multiprocessing
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

import uvicorn
from dotenv import load_dotenv

RESTART_CODE = 3  # same as crcontent/web.py


def _exit_with_parent(pid: int) -> None:
    # Wait on the process itself, not on a pipe: on Windows a pending read on stdin blocks every DLL that
    # initialises its C runtime (numpy, torch...) until the read returns.
    if sys.platform == "win32":
        import ctypes

        SYNCHRONIZE, INFINITE = 0x00100000, 0xFFFFFFFF
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(SYNCHRONIZE, False, pid)
        if handle:
            kernel32.WaitForSingleObject(handle, INFINITE)
    else:
        # by pid, not getppid(): an engine restarted after the folders change is the old engine's child, not the app's
        while True:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            except PermissionError:
                pass  # alive, owned by someone else
            time.sleep(1)
    os._exit(0)


def _start_cloud_server() -> None:
    """CLOUD_URL on this computer: run the cloud server inside the engine, so it starts and stops with the app."""
    from urllib.parse import urlparse
    url = urlparse(os.getenv("CLOUD_URL", "").strip())
    if url.hostname not in ("localhost", "127.0.0.1"):
        return
    try:
        # the installed engine bundles server/ but not its secrets: they come from the data folder's .env
        from server.main import app as cloud_app
    except (Exception, SystemExit) as e:  # database unreachable (offline, DNS) too: the engine must still start
        e = str(e).splitlines()[0][:200]
        print(f"Cloud server not started: {e}", flush=True)
        return
    config = uvicorn.Config(cloud_app, host="127.0.0.1", port=url.port or 80, log_level="warning")
    # daemon thread in the engine process: it dies with the engine, which dies with the app (--parent-pid)
    threading.Thread(target=uvicorn.Server(config).run, daemon=True).start()


def _serve_with_reload(port: int) -> None:
    """Run the engine in a child process and restart it whenever code in crcontent/ or web/ changes.

    uvicorn's own reloader asks the old server to stop with Ctrl+C, which never arrives on Windows when the engine is
    started without a console (npm run dev, the desktop app): the old code then keeps serving forever. Killing the
    child always works, and --parent-pid makes the child exit with this process.
    """
    from watchfiles import PythonFilter, watch

    cmd = [sys.executable, os.path.abspath(__file__), "--no-browser", "--port", str(port), "--parent-pid", str(os.getpid())]
    root = os.path.dirname(os.path.abspath(__file__))
    env = {**os.environ, "CRCONTENT_RELOADER": "1"}  # the engine exits with RESTART_CODE to ask for a fresh start
    child = subprocess.Popen(cmd, cwd=root, env=env)
    try:
        for changes in watch(os.path.join(root, "crcontent"), os.path.join(root, "web"), watch_filter=PythonFilter(),
                             yield_on_timeout=True, rust_timeout=1000):
            if not changes:
                if child.poll() == RESTART_CODE:
                    print("Restarting the engine", flush=True)
                    child = subprocess.Popen(cmd, cwd=root, env=env)
                continue
            names = ", ".join(sorted({os.path.relpath(path, root) for _, path in changes}))
            print(f"Code changed ({names}); restarting the engine", flush=True)
            child.kill()
            child.wait()
            child = subprocess.Popen(cmd, cwd=root, env=env)
    finally:
        child.kill()


if __name__ == "__main__":
    multiprocessing.freeze_support()  # the frozen engine.exe starts motion.py's frame renderers as copies of itself
    if len(sys.argv) > 2 and sys.argv[1] == "-m":  # `engine.exe -m demucs ...`: the frozen engine has no python to run -m with
        import runpy
        from crcontent import addons
        addons.activate()  # demucs lives in the AI add-on, which this fresh process hasn't put on its path yet
        sys.argv = sys.argv[2:]
        runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
        sys.exit(0)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--reload", action="store_true")
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--parent-pid", type=int)
    args = p.parse_args()

    if sys.platform == "darwin" and not os.getenv("SSL_CERT_FILE"):
        # python.org's Python on a Mac has no certificates of its own (and the frozen engine never will), so downloads
        # through urllib (Whisper's models) fail; requests brings certifi, and everything else can use it too
        import certifi
        os.environ["SSL_CERT_FILE"] = certifi.where()

    from crcontent.config import CODE_DIR, ROOT
    ROOT.mkdir(parents=True, exist_ok=True)  # a chosen data folder can be gone (renamed, an unplugged drive)
    if not (ROOT / ".env").exists() and (CODE_DIR / ".env.example").exists():
        shutil.copy(CODE_DIR / ".env.example", ROOT / ".env")  # first run: a .env to fill in the API keys
    load_dotenv(ROOT / ".env")
    if args.parent_pid:
        threading.Thread(target=_exit_with_parent, args=(args.parent_pid,), daemon=True).start()
    if not args.no_browser and not args.reload:
        webbrowser.open(f"http://127.0.0.1:{args.port}")
    if args.reload:
        _serve_with_reload(args.port)
    else:
        # graceful-shutdown cap: an open video stream must not block shutting down
        _start_cloud_server()
        from crcontent.web import app
        uvicorn.run(app, host="127.0.0.1", port=args.port, timeout_graceful_shutdown=3)
