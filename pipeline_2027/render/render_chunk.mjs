import fs from "node:fs";
import path from "node:path";
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";

const [specPath, chunkIdxRaw, totalChunksRaw, outPath] = process.argv.slice(2);
if (!specPath || chunkIdxRaw === undefined || !totalChunksRaw || !outPath) {
  console.error("Usage: node render_chunk.mjs <story_spec.json> <chunkIdx> <totalChunks> <out.mp4>");
  process.exit(1);
}

const storySpec = JSON.parse(fs.readFileSync(path.resolve(specPath), "utf-8"));
const chunkIdx = Number(chunkIdxRaw);
const totalChunks = Number(totalChunksRaw);
const totalFrames = Number(storySpec.totalFrames);

const chunkSize = Math.ceil(totalFrames / totalChunks);
const startFrame = chunkIdx * chunkSize;
const endFrame = Math.min(totalFrames - 1, (chunkIdx + 1) * chunkSize - 1);

if (startFrame > endFrame) {
  console.log(`Chunk ${chunkIdx} empty (${startFrame}..${endFrame}), skipping.`);
  process.exit(0);
}

console.log(`Rendering chunk ${chunkIdx}/${totalChunks}: frames ${startFrame}..${endFrame} of ${totalFrames}`);

const chromiumOptions = {
  gl: "swiftshader",
  enableMultiProcessOnLinux: true,
};

const serveUrl = await bundle({
  entryPoint: path.resolve("src/index.ts"),
});

const composition = await selectComposition({
  serveUrl,
  id: "Short2027",
  inputProps: { storySpec },
  chromiumOptions,
});

let lastPct = -1;
await renderMedia({
  composition,
  serveUrl,
  codec: "h264",
  crf: 18,
  outputLocation: path.resolve(outPath),
  inputProps: { storySpec },
  frameRange: [startFrame, endFrame],
  concurrency: 1,
  chromiumOptions,
  timeoutInMilliseconds: 180000,
  onProgress: ({ progress }) => {
    const pct = Math.floor(progress * 10) * 10;
    if (pct > lastPct) {
      lastPct = pct;
      console.log(`chunk ${chunkIdx} progress: ${pct}%`);
    }
  },
});

console.log(`Finished chunk ${chunkIdx} -> ${outPath}`);
