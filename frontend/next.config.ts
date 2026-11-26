import { dirname } from "node:path";
import { fileURLToPath } from "node:url";
import type { NextConfig } from "next";

const here = dirname(fileURLToPath(import.meta.url));

const nextConfig: NextConfig = {
  // Plain static files in out/: the desktop app (src-tauri) bundles them; the engine API is called from the browser.
  output: "export",
  turbopack: {
    // the project root, not frontend/: the live preview plays the render's own graphics, from ../remotion/src
    root: dirname(here),
    // ...with the frontend's one copy of React and Remotion (the remotion/ project has its own; two Reacts or two
    // Remotions break the player's hooks)
    resolveAlias: Object.fromEntries(
      ["react", "react-dom", "react/jsx-runtime", "react/jsx-dev-runtime", "remotion", "@remotion/fonts", "@remotion/player"]
        .map((m) => [m, `./node_modules/${m}`]),  // relative to this file (Turbopack refuses Windows absolute paths)
    ),
  },
  // dev only: keep Next's badge off the navigation rail's Settings button
  devIndicators: { position: "bottom-right" },
};

export default nextConfig;
