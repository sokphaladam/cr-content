import { loadFont } from "@remotion/fonts";
import { useEffect, useState } from "react";
import { cancelRender, continueRender, delayRender, staticFile } from "remotion";

/** The Short's caption face (a data: URL, or a file in the public dir); "" = `fallback`. Rendering waits for it.
 *  family: the name it's loaded under (each face its own: a second one under the same name would replace the first). */
export function useFont(file: string | undefined, family = "ShortHeavy", fallback = "Arial Black, system-ui, sans-serif"): string {
  const [handle] = useState(() => (file ? delayRender("font") : null));
  useEffect(() => {
    if (handle === null || !file) return;
    loadFont({
      family, url: file.startsWith("data:") ? file : staticFile(file),
      format: /^data:font\/otf|\.otf$/i.test(file) ? "opentype" : "truetype",  // a data: URL has no extension to go by
    }).then(() => continueRender(handle), cancelRender);
  }, [file, handle, family]);
  return file ? family : fallback;
}
