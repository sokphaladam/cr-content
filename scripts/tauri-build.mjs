// `tauri build` with CI=true (as on GitHub Actions): skips the Finder AppleScript that styles the macOS DMG window,
// which holds the volume busy so bundle_dmg.sh intermittently fails to unmount it (and leaves it mounted).
import { spawnSync } from "node:child_process";

const r = spawnSync("npx", ["tauri", "build", ...process.argv.slice(2)],
  { stdio: "inherit", shell: process.platform === "win32", env: { ...process.env, CI: "true" } });
process.exit(r.status ?? 1);
