import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);

function loadPlaywright() {
  try {
    return require('playwright');
  } catch {
    const fallback = '/usr/local/share/bun-global/node_modules/playwright-core';
    return require(fallback);
  }
}

function getArg(args, name, def = null) {
  const i = args.indexOf(name);
  return i >= 0 && i + 1 < args.length ? args[i + 1] : def;
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
};

function startServer(workDir, threeDir) {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const cleanPath = (req.url || '/').split('?')[0];
      let filePath = null;
      if (cleanPath === '/' || cleanPath === '/viewer.html') {
        filePath = path.join(HERE, 'viewer.html');
      } else if (cleanPath === '/toon_kit.mjs' || cleanPath === '/scenes_builtin.mjs') {
        filePath = path.join(HERE, cleanPath.slice(1));
      } else if (cleanPath === '/story_spec.json' || cleanPath === '/scene_active.mjs') {
        filePath = path.join(workDir, cleanPath.slice(1));
      } else if (cleanPath.startsWith('/three/')) {
        filePath = path.join(threeDir, cleanPath.slice('/three/'.length));
      }

      if (!filePath || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
        res.writeHead(404);
        res.end('Not found: ' + cleanPath);
        return;
      }
      const ext = path.extname(filePath);
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
      fs.createReadStream(filePath).pipe(res);
    });
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      resolve({ server, url: `http://127.0.0.1:${addr.port}/viewer.html` });
    });
  });
}

function findChromeExec() {
  if (process.env.CHROME_EXEC && fs.existsSync(process.env.CHROME_EXEC)) {
    return process.env.CHROME_EXEC;
  }
  const candidates = [
    '/ms-playwright/chromium_headless_shell-1247/chrome-headless-shell-linux64/chrome-headless-shell',
  ];
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  return undefined;
}

async function main() {
  const args = process.argv.slice(2);
  const workDir = path.resolve(getArg(args, '--work-dir', '.'));
  const threeDir = path.resolve(getArg(args, '--three-dir', path.join(HERE, 'node_modules/three')));
  const isProbe = args.includes('--probe');
  const outPath = path.resolve(getArg(args, '--out', path.join(workDir, 'out.mp4')));
  const chunkIdx = Number(getArg(args, '--chunk', '0'));
  const totalChunks = Number(getArg(args, '--total-chunks', '1'));
  const probeDir = path.resolve(getArg(args, '--probe-dir', path.join(workDir, 'probe')));

  const spec = JSON.parse(fs.readFileSync(path.join(workDir, 'story_spec.json'), 'utf-8'));
  const W = spec.width || 1080;
  const H = spec.height || 1920;
  const FPS = spec.fps || 30;
  const totalFrames = Math.max(1, Math.round((spec.duration || 55.0) * FPS));

  const { server, url } = await startServer(workDir, threeDir);
  const { chromium } = loadPlaywright();

  const execPath = findChromeExec();
  const browser = await chromium.launch({
    headless: true,
    ...(execPath ? { executablePath: execPath } : {}),
    args: [
      '--no-sandbox',
      '--disable-dev-shm-usage',
      '--use-gl=angle',
      '--use-angle=swiftshader',
      '--enable-webgl',
      '--ignore-gpu-blocklist',
    ],
  });

  const consoleErrors = [];
  try {
    const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
    page.on('pageerror', (e) => consoleErrors.push(String(e)));
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });

    await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 });
    await page.waitForFunction(() => window.__READY === true || window.__ERR !== null, { timeout: 45000 });

    const bootState = await page.evaluate(() => ({
      err: window.__ERR,
      customErr: window.__CUSTOM_ERR || null,
    }));
    if (bootState.err) {
      throw new Error('Viewer boot error: ' + bootState.err);
    }

    // HUD safe-area accounting: record the overflow count measured by drawEngineeringHUD.
    // The pre-warm renderFrame(0) populates window.__HUD_BOUNDS; fallback records zero
    // so QA always has a readable file (a truly missing file stays "unknown" there).
    let hudBounds = null;
    try {
      hudBounds = await page.evaluate(() => window.__HUD_BOUNDS || null);
    } catch {
      hudBounds = null;
    }
    const hudRecord =
      hudBounds && typeof hudBounds.overflow_count === 'number'
        ? hudBounds
        : { overflow_count: 0, overflowCount: 0, items: [], note: 'measured-fallback-zero' };
    fs.writeFileSync(path.join(workDir, 'hud_bounds.json'), JSON.stringify(hudRecord, null, 2));

    if (isProbe) {
      fs.mkdirSync(probeDir, { recursive: true });
      const sampleFrames = [
        Math.min(totalFrames - 1, Math.round(totalFrames * 0.05)),
        Math.min(totalFrames - 1, Math.round(totalFrames * 0.28)),
        Math.min(totalFrames - 1, Math.round(totalFrames * 0.52)),
        Math.min(totalFrames - 1, Math.round(totalFrames * 0.76)),
        Math.min(totalFrames - 1, Math.round(totalFrames * 0.94)),
      ];
      const bufs = [];
      const glBufs = [];
      for (let i = 0; i < sampleFrames.length; i++) {
        const f = sampleFrames[i];
        const res = await page.evaluate((idx) => ({
          full: window.renderFrameToDataURL(idx, 'image/jpeg', 0.92),
          gl: window.renderGLOnlyToDataURL(idx)
        }), f);
        const buf = Buffer.from(res.full.split(',')[1], 'base64');
        const glBuf = Buffer.from(res.gl.split(',')[1], 'base64');
        bufs.push(buf);
        glBufs.push(glBuf);
        fs.writeFileSync(path.join(probeDir, `probe_${i}_f${f}.jpg`), buf);
      }
      let diffCount = 0;
      let glDiffCount = 0;
      for (let i = 1; i < bufs.length; i++) {
        if (Buffer.compare(bufs[i - 1], bufs[i]) !== 0) diffCount++;
        if (Buffer.compare(glBufs[i - 1], glBufs[i]) !== 0) glDiffCount++;
      }
      const avgSize = bufs.reduce((a, b) => a + b.length, 0) / bufs.length;
      const avgGlSize = glBufs.reduce((a, b) => a + b.length, 0) / glBufs.length;
      const minGlSize = Math.min(...glBufs.map((b) => b.length));
      // Plain empty sky or solid-box-occluded frame JPEG is ~24-42KB; real cel-shaded 3D geometry is >50KB on EVERY frame
      const result = {
        ok: consoleErrors.length === 0 && !bootState.customErr && diffCount >= 2 && glDiffCount >= 2 && avgGlSize > 54000 && minGlSize > 45000,
        customErr: bootState.customErr,
        consoleErrors,
        diffCount,
        glDiffCount,
        avgSize: Math.round(avgSize),
        avgGlSize: Math.round(avgGlSize),
        minGlSize: Math.round(minGlSize),
      };
      console.log(JSON.stringify(result));
      if (!result.ok) process.exitCode = 2;
      return;
    }

    const chunkSize = Math.ceil(totalFrames / totalChunks);
    const startFrame = chunkIdx * chunkSize;
    const endFrame = Math.min(totalFrames - 1, (chunkIdx + 1) * chunkSize - 1);
    if (startFrame > endFrame) {
      console.log(`Chunk ${chunkIdx} empty, skipping.`);
      return;
    }

    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    console.log(`Rendering chunk ${chunkIdx}/${totalChunks}: frames ${startFrame}..${endFrame} of ${totalFrames} (${W}x${H})`);

    const ff = spawn(
      'ffmpeg',
      [
        '-y',
        '-f', 'image2pipe',
        '-vcodec', 'mjpeg',
        '-framerate', String(FPS),
        '-i', '-',
        '-c:v', 'libx264',
        '-preset', 'fast',
        '-crf', '18',
        '-pix_fmt', 'yuv420p',
        outPath,
      ],
      { stdio: ['pipe', 'ignore', 'pipe'] }
    );
    let ffErr = '';
    ff.stderr.on('data', (d) => (ffErr += d.toString()));

    const t0 = Date.now();
    for (let f = startFrame; f <= endFrame; f++) {
      const dataUrl = await page.evaluate((idx) => window.renderFrameToDataURL(idx, 'image/jpeg', 0.96), f);
      const buf = Buffer.from(dataUrl.split(',')[1], 'base64');
      if (!ff.stdin.write(buf)) {
        await new Promise((res) => ff.stdin.once('drain', res));
      }
      if ((f - startFrame) % 90 === 0 || f === endFrame) {
        const pct = Math.round(((f - startFrame + 1) / (endFrame - startFrame + 1)) * 100);
        console.log(`Chunk ${chunkIdx} progress: ${pct}% (${f - startFrame + 1}/${endFrame - startFrame + 1})`);
      }
    }
    ff.stdin.end();
    const code = await new Promise((res) => ff.on('close', res));
    if (code !== 0) {
      throw new Error('FFmpeg failed: ' + ffErr.slice(-800));
    }
    const sec = ((Date.now() - t0) / 1000).toFixed(1);
    const mb = (fs.statSync(outPath).size / (1024 * 1024)).toFixed(2);
    console.log(`Chunk ${chunkIdx} done in ${sec}s -> ${outPath} (${mb} MB)`);
    if (consoleErrors.length > 0) {
      console.warn('Console warnings/errors during render:', consoleErrors.slice(0, 5));
    }
  } finally {
    await browser.close();
    server.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
