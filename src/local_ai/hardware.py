"""Mac hardware detection and RAM-matched model recommendations."""

import copy
import json
import os
import platform
import subprocess
from dataclasses import dataclass
from typing import Any, Dict, Optional

from src.config import resource_path

GIB = 1024 ** 3


@dataclass(frozen=True)
class HardwareInfo:
    ram_bytes: int
    arch: str  # "arm64" or "x86_64"

    @property
    def ram_gb(self) -> int:
        return max(1, round(self.ram_bytes / GIB))

    @property
    def is_apple_silicon(self) -> bool:
        return self.arch == "arm64"

    @property
    def label(self) -> str:
        chip = "Apple Silicon" if self.is_apple_silicon else "Intel"
        return f"{self.ram_gb} GB {chip} Mac"


def _sysctl(name: str) -> Optional[str]:
    try:
        out = subprocess.run(["sysctl", "-n", name], capture_output=True, text=True, timeout=5)
        return out.stdout.strip() if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def total_ram_bytes() -> int:
    value = _sysctl("hw.memsize")
    if value and value.isdigit():
        return int(value)
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")


def cpu_arch() -> str:
    """Hardware architecture, even when Python itself runs under Rosetta."""
    if _sysctl("hw.optional.arm64") == "1":
        return "arm64"
    machine = platform.machine().lower()
    return "arm64" if machine in ("arm64", "aarch64") else "x86_64"


def detect() -> HardwareInfo:
    return HardwareInfo(ram_bytes=total_ram_bytes(), arch=cpu_arch())


def load_catalog() -> Dict[str, Any]:
    with open(resource_path("src/local_ai/catalog.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def find_model(catalog: Dict[str, Any], model_id: str) -> Optional[Dict[str, Any]]:
    for tier in catalog["tiers"]:
        for model in tier["models"]:
            if model["id"] == model_id:
                return model
    return None


def recommended_tier_id(catalog: Dict[str, Any], ram_gb: int) -> str:
    """Largest tier this Mac can run without swapping."""
    fitting = [t for t in catalog["tiers"] if t["min_ram_gb"] <= ram_gb]
    return (fitting[-1] if fitting else catalog["tiers"][0])["id"]


def annotate_catalog(catalog: Dict[str, Any], info: HardwareInfo) -> Dict[str, Any]:
    """Copy of the catalog with `recommended` and `fits` flags for the UI.

    `fits` is False when a model needs more RAM than this Mac has; the UI must
    ask for confirmation before downloading it.
    """
    annotated = copy.deepcopy(catalog)
    rec_tier = recommended_tier_id(catalog, info.ram_gb)
    for tier in annotated["tiers"]:
        tier["recommended"] = tier["id"] == rec_tier
        tier["fits"] = tier["min_ram_gb"] <= info.ram_gb
        for i, model in enumerate(tier["models"]):
            model["fits"] = model["min_ram_gb"] <= info.ram_gb
            model["recommended"] = tier["recommended"] and i == 0
    annotated["hardware"] = {"ram_gb": info.ram_gb, "arch": info.arch, "label": info.label}
    return annotated


def recommended_model(catalog: Dict[str, Any], info: HardwareInfo) -> Dict[str, Any]:
    tier_id = recommended_tier_id(catalog, info.ram_gb)
    tier = next(t for t in catalog["tiers"] if t["id"] == tier_id)
    return tier["models"][0]


def ram_warning(model: Dict[str, Any], info: HardwareInfo) -> Optional[str]:
    """Plain-English warning when a model is too big for this Mac, else None."""
    if model["min_ram_gb"] <= info.ram_gb:
        return None
    return (f"This brain needs about {model['min_ram_gb']} GB of memory, but your Mac has "
            f"{info.ram_gb} GB. It may run slowly and make other apps lag. Download anyway?")
