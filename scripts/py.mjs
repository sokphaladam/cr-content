// Runs a Python script with the project's .venv Python (macOS has no `python` command, Windows no `python3`).
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";

const py = [".venv/Scripts/python.exe", ".venv/bin/python"].find(existsSync)
  ?? (process.platform === "win32" ? "python" : "python3");
process.exit(spawnSync(py, process.argv.slice(2), { stdio: "inherit" }).status ?? 1);
