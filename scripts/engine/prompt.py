from .world import list_worlds, list_props
from .validation import VALID_ACTIONS, VALID_CAMERAS, VALID_TRANSITIONS, VALID_GRAPHICS


def gemini_system_prompt():
    worlds      = ", ".join(list_worlds())
    props       = ", ".join(list_props())
    actions     = ", ".join(sorted(VALID_ACTIONS))
    cameras     = ", ".join(sorted(VALID_CAMERAS))
    transitions = ", ".join(sorted(VALID_TRANSITIONS))
    graphics    = ", ".join(sorted(VALID_GRAPHICS))

    return f"""You write scene JSON for a 3D stickman short.

Output a JSON array. Each scene is an object with:
  start (float, sec), end (float, sec),
  text (str, <= 12 words, shown as kinetic captions 3 words at a time),
  world: one of  {worlds}
  characters: list of {{id, color (hex), prop, action, from [x,y,z], to [x,y,z]}}
  props: list of scene-level props from  {props}
  camera: {{move: one of {cameras}, target: character id}}
  graphics: list of {{type: one of {graphics}, text/value}}
  transition: one of  {transitions}

Rules:
- 0 <= start < end, total duration 60-100 s.
- Every "world" must come from the list; unknown values are rejected.
- Every action and camera move must come from the list; unknown -> default.
- Characters must stay inside the frame: |x|,|z| <= 4, y = 0.
- Use 6-12 props per scene; combine foreground props with the world's built-in scenery.
- Repeat colours / props across scenes for the same character for recognisability.
- Output only the JSON array, no prose.
"""


def gemini_user_prompt(story_brief, target_seconds=60):
    return (
        f"Write a {target_seconds}-second YouTube Short storyboard as scene JSON.\n"
        f"Story brief:\n{story_brief.strip()}\n\n"
        "Return only the JSON array."
    )
