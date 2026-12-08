"""Render every world once and assert < 300 ms/frame at 720x1280."""
import time, sys
import numpy as np
from engine.world import list_worlds, list_props
from engine.compose import render_scene_frame
from engine.rasterizer import warmup

W, H = 720, 1280
N = 6
BUDGET_MS = 300.0
FRAME_OK = True

warmup()


def make_scene(world):
    return {
        "start": 0.0, "end": 3.0,
        "text": "Testing every world",
        "world": world,
        "characters": [
            {"id": "hero", "color": "#FA8072", "prop": "cap", "hat": "cap",
             "action": "idle", "from": [0, 0, 0], "to": [0, 0, 0]},
        ],
        "props": [],
        "camera": {"move": "push_in"},
        "graphics": [],
        "transition": "fade",
    }


results = []
for name in list_worlds():
    scene = make_scene(name)
    render_scene_frame(scene, 0.5, W, H)
    t0 = time.perf_counter()
    frame = None
    for i in range(N):
        frame = render_scene_frame(scene, 0.5 + i * 0.05, W, H)
    dt = (time.perf_counter() - t0) / N * 1000.0
    std = float(frame.std())
    ok = dt < BUDGET_MS and std > 5.0
    if not ok:
        FRAME_OK = False
    results.append((name, dt, std, ok))

print(f"{'world':<20} {'ms':>7} {'std':>6}  ok")
print("-" * 42)
for name, dt, std, ok in results:
    print(f"{name:<20} {dt:>7.1f} {std:>6.1f}  {'OK' if ok else 'FAIL'}")

worst = max(results, key=lambda r: r[1])
total_ms = sum(r[1] for r in results)
print("-" * 42)
print(f"worlds tested: {len(results)}")
print(f"worst: {worst[0]} {worst[1]:.1f} ms (budget {BUDGET_MS:.0f} ms)")
print(f"mean:  {total_ms / len(results):.1f} ms")
print(f"props available: {len(list_props())}")

if not FRAME_OK:
    print("FAIL: some world exceeded the 300 ms budget or rendered blank")
    sys.exit(1)

print("ALL WORLDS OK")
