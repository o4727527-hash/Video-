"""Frame-by-frame client for the three.js 3D stage (studio/physics/dist/stage.html), driven by Playwright (SwiftShader, no GPU)."""
import http.server
import io
import shutil
import socketserver
import threading
from functools import partial
from pathlib import Path
import numpy as np
from PIL import Image

W, H = 1080, 1920
DIST = Path(__file__).resolve().parents[1] / "physics" / "dist"


def available():
    return (DIST / "stage.html").exists()


class Stage:
    def __init__(self, sets_dir=None):
        from playwright.sync_api import sync_playwright
        if sets_dir and Path(sets_dir).exists():
            shutil.copytree(sets_dir, DIST / "sets", dirs_exist_ok=True)
        handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(DIST))
        handler.log_message = lambda *a, **k: None
        self.srv = socketserver.TCPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.pw = sync_playwright().start()
        self.b = self.pw.chromium.launch(args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        self.pg = self.b.new_page(viewport={"width": 540, "height": 960}, device_scale_factor=1)
        self.pg.on("pageerror", lambda e: print(f"[stage3d] page error: {str(e)[:160]}"))
        self.pg.goto(f"http://127.0.0.1:{self.srv.server_address[1]}/stage.html", wait_until="load")

    def load(self, spec):
        self.pg.evaluate("window.__ready = false")
        self.pg.evaluate("s => window.__load(s)", spec)
        self.pg.wait_for_function("window.__ready === true", timeout=60000)

    def frame(self, u, talk, blink, beat, t, kind):
        self.pg.evaluate("a => window.__frame(a)", {"u": float(u), "talk": int(talk), "blink": bool(blink), "beat": float(beat), "t": float(t), "kind": str(kind)})
        png = self.pg.screenshot(type="png")
        return np.array(Image.open(io.BytesIO(png)).convert("RGB").resize((W, H), Image.BICUBIC))

    def close(self):
        try:
            self.b.close()
            self.pw.stop()
            self.srv.shutdown()
        except Exception:
            pass
