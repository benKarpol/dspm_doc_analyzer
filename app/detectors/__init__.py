"""Detection entry point: combines the regex and LLM detectors."""

import re

from app.config import Settings
from app.detectors.llm import LLMUnavailable, detect_llm, status as llm_status
from app.detectors.patterns import detect_patterns
from app.detectors.types import DEFAULT_TYPES, ENTITY_TYPES, parse_types

MODES = ("regex", "llm", "hybrid")

__all__ = ["detect", "llm_status", "parse_types", "ENTITY_TYPES", "DEFAULT_TYPES", "MODES", "LLMUnavailable"]


def _key(text: str) -> str:
    return re.sub(r"[\s-]", "", text).lower()


def detect(text: str, types, mode: str, settings: Settings):
    """Return (detections, warnings). Raises LLMUnavailable only when mode == 'llm'."""
    if mode not in MODES:
        raise ValueError(f"Unknown detector '{mode}'. Valid: {', '.join(MODES)}")

    warnings = []
    found = detect_patterns(text, types) if mode in ("regex", "hybrid") else []

    if mode in ("llm", "hybrid"):
        try:
            llm_items = detect_llm(text, types, settings)
        except LLMUnavailable as exc:
            if mode == "llm":
                raise
            warnings.append(f"LLM unavailable, used pattern detection only ({exc})")
            llm_items = []
        known = {_key(i["text"]) for i in found}
        for item in llm_items:
            if _key(item["text"]) not in known:
                known.add(_key(item["text"]))
                found.append(item)
    return found, warnings
