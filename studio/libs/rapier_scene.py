"""React Three Rapier (https://github.com/pmndrs/react-three-rapier): real 3D rigid-body physics for falling / collapse / explosion scenes.
studio/physics is a small Vite + React app; Playwright steps the physics one frame at a time and screenshots it."""
import http.server
import socketserver
import threading
from functools import partial
from pathlib import Path
import io
import numpy as np
from PIL import Image

W, H = 1080, 1920


def available():
    return (Path(__file__).resolve().parents[1] / "physics" / "dist" / "index.html").exists()


def render(kind, seconds, fps=30):
    """Returns a list of RGB frames or None when the physics bundle / Playwright is unavailable."""
    dist = Path(__file__).resolve().parents[1] / "physics" / "dist"
    if not (dist / "index.html").exists():
        return None
    try:
        from playwright.sync_api import sync_playwright
        handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(dist))
        handler.log_message = lambda *a, **k: None
        srv = socketserver.TCPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        frames = []
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
            pg = b.new_page(viewport={"width": W // 2, "height": H // 2}, device_scale_factor=1)
            pg.goto(f"http://127.0.0.1:{port}/index.html?kind={kind}", wait_until="load")
            pg.wait_for_function("window.__ready === true", timeout=60000)
            for _ in range(int(seconds * fps)):
                pg.evaluate(f"window.__step({1.0 / fps})")
                png = pg.screenshot(type="png")
                frames.append(np.asarray(Image.open(io.BytesIO(png)).convert("RGB").resize((W, H), Image.LANCZOS)))
            b.close()
        srv.shutdown()
        return frames
    except Exception as e:
        print(f"[rapier] unavailable: {e.__class__.__name__}: {str(e)[:160]}")
        return None
