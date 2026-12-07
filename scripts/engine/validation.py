VALID_WORLDS = {"harbor_night", "city_day", "camp", "default"}
VALID_ACTIONS = {
    "idle", "walk", "run", "sneak", "wave", "point", "talk", "look_around",
    "sit", "kneel", "fall", "jump", "carry", "steer", "salute",
    "celebrate", "shocked",
}
VALID_CAMERAS = {"push_in", "pull_out", "orbit", "pan", "tilt", "tracking", "whip_pan", "handheld"}
VALID_TRANSITIONS = {"shape_wipe", "fade", "slide_left", "none"}
VALID_GRAPHICS = {"date_stamp", "lower_third", "counter", "arrow", "timeline"}
VALID_PROPS = {"ship", "lamp", "truck", "tree", "tent", "building", "wheel", "box"}


def validate_script(script):
    errors = []
    if not isinstance(script, list):
        raise ValueError("Script must be a list of scene objects")
    out = []
    for i, sc in enumerate(script):
        if not isinstance(sc, dict):
            errors.append(f"scene {i}: not an object, dropped")
            continue
        s = dict(sc)
        for key, default in (("start", 0.0), ("end", 3.0), ("world", "default"),
                             ("characters", []), ("props", []),
                             ("camera", {}), ("graphics", []),
                             ("transition", "none"), ("text", "")):
            s.setdefault(key, default)

        if s["world"] not in VALID_WORLDS:
            errors.append(f"scene {i}: unknown world '{s['world']}', using default")
            s["world"] = "default"
        if s["transition"] not in VALID_TRANSITIONS:
            errors.append(f"scene {i}: unknown transition '{s['transition']}', using fade")
            s["transition"] = "fade"

        cam = s.get("camera", {})
        if not isinstance(cam, dict):
            cam = {}
        if cam.get("move", "push_in") not in VALID_CAMERAS:
            errors.append(f"scene {i}: unknown camera move '{cam.get('move')}', using push_in")
            cam["move"] = "push_in"
        s["camera"] = cam

        chars = []
        for j, c in enumerate(s.get("characters", [])):
            if not isinstance(c, dict):
                errors.append(f"scene {i} char {j}: not an object, dropped")
                continue
            c = dict(c)
            c.setdefault("id", f"char{j}")
            c.setdefault("color", "#FA8072")
            c.setdefault("prop", None)
            c.setdefault("action", "idle")
            c.setdefault("from", [0, 0, 0])
            c.setdefault("to", [0, 0, 0])
            if c["action"] not in VALID_ACTIONS:
                errors.append(f"scene {i} char {j}: unknown action '{c['action']}', using idle")
                c["action"] = "idle"
            chars.append(c)
        s["characters"] = chars

        gfx = []
        for g in s.get("graphics", []):
            if isinstance(g, dict) and g.get("type") in VALID_GRAPHICS:
                gfx.append(g)
            else:
                errors.append(f"scene {i}: unknown graphic '{g}', dropped")
        s["graphics"] = gfx

        s["props"] = [p for p in s.get("props", []) if p in VALID_PROPS]

        out.append(s)
    return out, errors
