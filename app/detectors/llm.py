"""Ollama-backed detector. Document text only ever goes to the configured Ollama server."""

import json
import re

import requests

from app.config import Settings
from app.detectors.types import ENTITY_TYPES

CHUNK_CHARS = 3500


class LLMUnavailable(RuntimeError):
    """Ollama cannot be reached or did not return a usable answer."""


PROMPT = """You are a data-protection engine that finds personal and sensitive data in documents.

Find ONLY values of these types:
{type_lines}

Rules:
- Copy each value EXACTLY as written in the document. Never invent or reformat values.
- Return the value only, without its label (e.g. "Passport No: X123" -> "X123").
- Do NOT return: field labels, section headings, company names, job titles, dates other than dates of birth,
  monetary amounts, percentages, invoice or order numbers, or anything that is not personal data.
- Documents may come from any country; identifiers follow local formats.
- When unsure, leave it out.

Example input:
Employee: Maria Garcia  DOB: 03/14/1988  SSN: 512-44-8901
Contact: maria.garcia@example.org, +1 (415) 555-0132  Total due: $4,200.00 (Acme Ltd)
Example output:
{{"sensitive": [{{"text": "Maria Garcia", "type": "person_name"}}, {{"text": "03/14/1988", "type": "date_of_birth"}},
{{"text": "512-44-8901", "type": "national_id"}}, {{"text": "maria.garcia@example.org", "type": "email"}},
{{"text": "+1 (415) 555-0132", "type": "phone"}}]}}

Return ONLY JSON of the form {{"sensitive": [{{"text": "...", "type": "..."}}]}}.

Document:
{chunk}
"""


def status(settings: Settings) -> dict:
    """Cheap reachability check (lists models; never runs inference)."""
    try:
        r = requests.get(f"{settings.ollama_base_url}/api/tags", timeout=3)
        r.raise_for_status()
        names = [m.get("name", "") for m in r.json().get("models", [])]
        wanted = settings.ollama_model
        available = any(n == wanted or n.split(":")[0] == wanted.split(":")[0] and ":" not in wanted for n in names)
        return {"reachable": True, "model": wanted, "model_available": available}
    except (requests.RequestException, ValueError):
        return {"reachable": False, "model": settings.ollama_model, "model_available": False}


def chunk_text(text: str, size: int = CHUNK_CHARS):
    """Split on line boundaries so values are never cut in half."""
    chunks, current, length = [], [], 0
    for line in text.split("\n"):
        if current and length + len(line) + 1 > size:
            chunks.append("\n".join(current))
            current, length = [], 0
        current.append(line)
        length += len(line) + 1
    if current:
        chunks.append("\n".join(current))
    return chunks or [""]


def parse_response(raw: str) -> list:
    try:
        data = json.loads(raw)
    except ValueError:
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            return []
        try:
            data = json.loads(raw[start:end + 1])
        except ValueError:
            return []
    items = data.get("sensitive", []) if isinstance(data, dict) else []
    return [i for i in items if isinstance(i, dict) and isinstance(i.get("text"), str) and isinstance(i.get("type"), str)]


def _squash(s: str) -> str:
    return re.sub(r"\s+", "", s).lower()


def detect_llm(text: str, types, settings: Settings) -> list:
    type_lines = "\n".join(f'- "{t}": {ENTITY_TYPES[t]}' for t in types)
    found = []
    for chunk in chunk_text(text):
        if not chunk.strip():
            continue
        try:
            r = requests.post(
                f"{settings.ollama_base_url}/api/generate",
                json={
                    "model": settings.ollama_model,
                    "prompt": PROMPT.format(type_lines=type_lines, chunk=chunk),
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0},
                },
                timeout=settings.ollama_timeout,
            )
            r.raise_for_status()
            raw = r.json().get("response", "")
        except (requests.RequestException, ValueError) as exc:
            raise LLMUnavailable(f"Ollama request failed: {exc}") from exc

        haystack = _squash(chunk)
        for item in parse_response(raw):
            value, kind = item["text"].strip(), item["type"].strip().lower()
            # Drop hallucinations: the value must literally occur in the chunk.
            if kind in types and len(value) >= 3 and _squash(value) in haystack:
                found.append({"text": value, "type": kind, "source": "llm"})
    return found
