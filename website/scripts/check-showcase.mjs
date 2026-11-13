// Fails the build when the homepage's displayed bar counts disagree.
//
// For each 3D showcase model it compares three numbers that must be equal:
//   1. the bars actually in the model file (public/models/*.glb)
//   2. the "N bars" caption in SHOWCASE_MODELS (src/lib/site.ts)
//   3. the total in the Classic demo's baked barlist (src/lib/demoData.json)
//
// This only reads committed files, so it runs on every build. Whether those
// files still match the engine is checked by the Python test
// vistadetail/tests/test_website_showcase_sync.py.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const site = readFileSync(join(root, "src/lib/site.ts"), "utf8");
const demo = JSON.parse(readFileSync(join(root, "src/lib/demoData.json"), "utf8"));

/** Sum of the per-group quantities the GLB exporter writes into the model. */
function glbBarCount(path) {
  const buf = readFileSync(path);
  if (buf.toString("latin1", 0, 4) !== "glTF") throw new Error(`${path}: not a GLB`);
  const jsonLen = buf.readUInt32LE(12);
  const gltf = JSON.parse(buf.toString("utf8", 20, 20 + jsonLen));
  return gltf.materials.reduce((n, m) => n + (m.extras?.qty ?? 0), 0);
}

const entry = /file:\s*"([^"]+)",\s*label:\s*"([^"]+)",[\s\S]*?note:\s*"([^"]*)"/g;
const problems = [];
let seen = 0;
for (const [, file, label, note] of site.matchAll(entry)) {
  seen += 1;
  const caption = Number(/(\d[\d,]*) bars/.exec(note)?.[1]?.replace(/,/g, ""));
  const model = glbBarCount(join(root, "public", file));
  // model file name == Classic demo id (box-culvert.glb <-> "box-culvert")
  const id = file.split("/").pop().replace(/\.glb$/, "");
  const classic = demo.classic.find((d) => d.id === id);
  if (caption !== model)
    problems.push(`${label}: caption says ${caption} bars, model ${file} has ${model}`);
  if (classic && classic.totalBars !== model)
    problems.push(`${label}: demo barlist has ${classic.totalBars} bars, model ${file} has ${model}`);
  if (!classic)
    problems.push(`${label}: no Classic demo entry with id "${id}"`);
}
if (seen === 0) problems.push("no SHOWCASE_MODELS entries found in src/lib/site.ts");

if (problems.length) {
  console.error("Homepage showcase is out of sync:\n  " + problems.join("\n  "));
  console.error("Re-run scripts/bake_website_glbs.py and website/scripts/bake_demo.py, then update the captions.");
  process.exit(1);
}
console.log(`showcase check: ${seen} models match their captions and demo barlists`);
