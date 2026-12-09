"""Optional plug-in interface for AI mesh generators (disabled by default)."""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional


class AIMeshProvider(ABC):
    """Abstract interface for external AI 3D mesh generation services (Meshy/Tripo/Hunyuan3D)."""

    provider_name: str = "abstract"
    env_key_name: str = ""

    def __init__(self, enabled: bool = False) -> None:
        self.enabled = enabled
        self.api_key: Optional[str] = os.environ.get(self.env_key_name) if self.env_key_name else None

    def is_ready(self) -> bool:
        return self.enabled and bool(self.api_key)

    @abstractmethod
    def generate_mesh(self, prompt: str, out_dir: Path) -> Path:
        """Generate a glTF/GLB mesh from a text prompt and return its local path."""


class MeshyProvider(AIMeshProvider):
    provider_name = "meshy"
    env_key_name = "MESHY_API_KEY"

    def generate_mesh(self, prompt: str, out_dir: Path) -> Path:
        if not self.is_ready():
            raise RuntimeError(
                "MeshyProvider is disabled or MESHY_API_KEY is not set in environment."
            )
        raise NotImplementedError("Enable and wire Meshy REST API v2 here when licensed.")


class TripoProvider(AIMeshProvider):
    provider_name = "tripo"
    env_key_name = "TRIPO_API_KEY"

    def generate_mesh(self, prompt: str, out_dir: Path) -> Path:
        if not self.is_ready():
            raise RuntimeError(
                "TripoProvider is disabled or TRIPO_API_KEY is not set in environment."
            )
        raise NotImplementedError("Enable and wire Tripo REST API here when licensed.")


class Hunyuan3DProvider(AIMeshProvider):
    provider_name = "hunyuan3d"
    env_key_name = "HUNYUAN3D_API_KEY"

    def generate_mesh(self, prompt: str, out_dir: Path) -> Path:
        if not self.is_ready():
            raise RuntimeError(
                "Hunyuan3DProvider is disabled or HUNYUAN3D_API_KEY is not set in environment."
            )
        raise NotImplementedError("Enable and wire Hunyuan3D endpoint here when licensed.")
