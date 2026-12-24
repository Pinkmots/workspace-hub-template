import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import * as esbuild from "esbuild";

const __dirname = dirname(fileURLToPath(import.meta.url));
const srcDir = resolve(__dirname, "src");
const distDir = resolve(__dirname, "dist");

const result = await esbuild.build({
  entryPoints: [resolve(srcDir, "app.js")],
  bundle: true,
  format: "iife",
  platform: "browser",
  target: ["es2020"],
  charset: "utf8",
  minify: true,
  write: false,
  logLevel: "info",
});

const jsBundle = result.outputFiles[0].text.replace(/<\/script/gi, "<\\/script");
const cssText = readFileSync(resolve(srcDir, "styles.css"), "utf-8").replace(/<\/style/gi, "<\\/style");
const template = readFileSync(resolve(srcDir, "template.html"), "utf-8");

// Use replacer functions so `$` sequences inside minified JS/CSS are never interpreted.
const finalHtml = template
  .replace("/* __WN_INLINE_CSS__ */", () => cssText)
  .replace("/* __WN_INLINE_JS__ */", () => jsBundle);

if (finalHtml.includes("__WN_INLINE_CSS__") || finalHtml.includes("__WN_INLINE_JS__")) {
  throw new Error("Build verification failed: unresolved inline placeholder left in panel.html");
}

const scriptMatches = [...finalHtml.matchAll(/<script>([\s\S]*?)<\/script>/g)];
if (scriptMatches.length !== 1) {
  throw new Error(`Build verification failed: expected 1 inline <script> block, found ${scriptMatches.length}`);
}

new vm.Script(scriptMatches[0][1], { filename: "panel.inline.js" });

mkdirSync(distDir, { recursive: true });
const outPath = resolve(distDir, "panel.html");
writeFileSync(outPath, finalHtml, "utf-8");
console.log(`[OK] Built single-file panel: ${outPath} (${Buffer.byteLength(finalHtml, "utf-8")} bytes)`);
