"""Whether the talking host can be drawn on this computer, and installing what it lacks without the AI add-on."""

import hashlib
import io
import shutil
import sys
import zipfile
from typing import get_args

import pytest
from fastapi.testclient import TestClient

from crcontent import addons, config, host
from crcontent.host import runtime
from crcontent.script import Host, HostCharacter


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(runtime, "_state", {"installing": False, "stage": "", "error": ""})


def test_numpy_is_the_add_ons():
    assert f"numpy=={runtime.WHEELS['numpy'][1]}" in addons.PINNED


def test_states(tmp_path, monkeypatch):
    for module in runtime.WHEELS:
        pytest.importorskip(module)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(host, "rhubarb", lambda: None)
    assert [runtime.check(c)[0] for c in get_args(HostCharacter)] == ["no_lipsync"] * 2
    program = tmp_path / "rhubarb.exe"
    program.write_text("not a program")
    monkeypatch.setattr(host, "rhubarb", lambda: program)
    assert runtime.check("raven")[0] == "failed"
    monkeypatch.setattr(runtime, "_launch", lambda *a: None)
    assert runtime.check("raven") == ("ready", "")
    monkeypatch.setattr(addons, "needed", lambda: True)  # none of the add-on's business
    assert runtime.check("raven") == ("ready", "")

    monkeypatch.setattr(runtime, "HERE", tmp_path)
    shutil.copytree(host.HERE / "raven", tmp_path / "raven")
    (tmp_path / "raven" / "rig.json").write_text('{"neck": [520, 330]}')
    assert runtime.check("raven")[0] == "bad_rig"
    (tmp_path / "raven" / "mouth" / "A.png").unlink()
    assert runtime.check("raven")[0] == "bad_art"

    monkeypatch.setattr(runtime, "missing", lambda: ["numpy"])
    state, message = runtime.check("raven")
    assert state == "no_libraries" and "numpy" in message and "add-on" not in message
    monkeypatch.setattr(sys, "platform", "linux")
    assert runtime.check("raven")[0] == "unsupported"


def test_a_render_without_the_libraries_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "missing", lambda: ["numpy"])
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(RuntimeError, match="Host tab"):
        host.overlay(tmp_path, "joined.mp4", Host(), 1, [], "t", (1080, 1920))


@pytest.mark.parametrize("change", [{"neck": [1]}, {"left": [5000, 1]}, {"face": [1, 1, 0, 5]}, {"right": ["a", 1]}, {"reach": [2, 1]}])
def test_a_broken_rig_is_refused(change):
    good = {"neck": [1, 1], "left": [1, 1], "right": [1, 1], "face": [1, 1, 5, 5], "reach": [0, 1]}
    runtime.check_rig(good, (100, 100))
    with pytest.raises(ValueError):
        runtime.check_rig({**good, **change}, (100, 100))


def test_the_right_build_is_picked(monkeypatch):
    class Reply:
        raise_for_status = staticmethod(lambda: None)
        names = ["x-1-cp311-cp311-macosx_14_0_arm64.whl", "x-1-cp311-cp311-macosx_11_0_arm64.whl", "x-1.tar.gz",
                 "x-1-cp311-cp311-macosx_10_9_x86_64.whl", "x-1-cp310-cp310-win_amd64.whl", "x-1-cp37-abi3-win_amd64.whl"]

        def json(self):
            return {"urls": [{"filename": n, "url": n, "digests": {"sha256": ""}} for n in self.names]}

    monkeypatch.setattr(runtime.requests, "get", lambda *a, **k: Reply())
    monkeypatch.setattr(sys, "version_info", type("V", (tuple,), {"major": 3, "minor": 11})((3, 11)))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(runtime.sysconfig, "get_platform", lambda: "win-amd64")
    assert runtime._wheel("x", "1")[0] == "x-1-cp37-abi3-win_amd64.whl"
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr("platform.machine", lambda: "arm64")
    assert runtime._wheel("x", "1")[0] == "x-1-cp311-cp311-macosx_11_0_arm64.whl"


def test_install_adds_only_what_is_missing(monkeypatch):
    """A made-up library, so the real ones stay as they are."""
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("hostlib_for_test/__init__.py", "ok = 1")
        z.writestr("hostlib_for_test.libs/a.dll", "x")
    data = data.getvalue()

    class Reply:
        content = data
        raise_for_status = staticmethod(lambda: None)

    digest = ["wrong"]
    monkeypatch.setattr(runtime, "WHEELS", {"json": ("json", "1"), "hostlib_for_test": ("hostlib", "1")})
    monkeypatch.setattr(runtime, "_wheel", lambda project, version: (project, digest[0]))
    monkeypatch.setattr(runtime.requests, "get", lambda url, **k: Reply())
    monkeypatch.setattr(host, "rhubarb", lambda: "there")
    assert runtime.missing() == ["hostlib_for_test"]
    runtime._install()
    assert "damaged" in runtime._state["error"] and not runtime.folder().exists()
    digest[0] = hashlib.sha256(data).hexdigest()
    runtime._install()
    assert runtime.missing() == []
    assert sorted(p.name for p in runtime.folder().iterdir()) == ["hostlib_for_test", "hostlib_for_test.libs"]


def test_endpoints(monkeypatch):
    from crcontent import web

    monkeypatch.setattr(runtime, "check", lambda character: ("no_libraries", character))
    started = []
    monkeypatch.setattr(runtime, "install", lambda: started.append(1))
    client = TestClient(web.app)
    assert client.get("/api/host/runtime?character=raven").json() == {
        "state": "no_libraries", "message": "raven", "installing": False, "stage": "", "error": ""}
    assert not started
    assert client.post("/api/host/runtime/install").status_code == 200 and started
    assert client.get("/api/host/runtime?character=../x").status_code == 422
