"""Shared pytest path setup for the Video Factory test suite.

Inserts the ``scripts/`` directory into ``sys.path`` at import time so tests
can use the same bare imports as the production entry points
(``import utils.llm_client``, ``import stage5_render``, ``import subtitles``).
No heavy third-party dependency is imported at module scope; production
modules import their own heavy libraries lazily inside functions.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"

if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
