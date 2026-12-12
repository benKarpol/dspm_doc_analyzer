"""PDF text extraction, value-to-coordinate matching and redaction (PyMuPDF)."""

import re
from typing import Any, Dict, List

import pymupdf as fitz

Word = Dict[str, Any]


def open_pdf(data: bytes) -> fitz.Document:
    """Open PDF bytes; raise ValueError for anything that is not a readable, non-empty PDF."""
    if not data.lstrip()[:5] == b"%PDF-":
        raise ValueError("Not a PDF file")
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:  # fitz raises several error types
        raise ValueError(f"Unreadable PDF: {exc}") from exc
    if doc.needs_pass:
        raise ValueError("Password-protected PDFs are not supported")
    if len(doc) == 0:
        raise ValueError("PDF has no pages")
    return doc


def extract_words(doc: fitz.Document) -> List[List[Word]]:
    """Per page: words in reading order with their bounding box and (block, line) position."""
    pages = []
    for index, page in enumerate(doc):
        words = [
            {"text": w[4], "bbox": list(w[:4]), "page": index, "line": (w[5], w[6])}
            for w in page.get_text("words", sort=True)
        ]
        pages.append(words)
    return pages


def build_text(pages: List[List[Word]]) -> str:
    """Document text for the detectors: words joined by spaces, one text line per newline."""
    lines = []
    for words in pages:
        current, key = [], None
        for w in words:
            if key is not None and w["line"] != key:
                lines.append(" ".join(current))
                current = []
            current.append(w["text"])
            key = w["line"]
        if current:
            lines.append(" ".join(current))
        lines.append("")
    return "\n".join(lines)


def blank_pages(doc: fitz.Document, pages: List[List[Word]]) -> List[int]:
    """1-based page numbers with no selectable text but with images (likely scans; OCR is not included)."""
    return [i + 1 for i, words in enumerate(pages) if not words and doc[i].get_images()]


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


def find_matches(pages: List[List[Word]], detections: List[Dict[str, str]]):
    """Locate every occurrence of every detected value.

    Matching ignores whitespace and case, tolerates punctuation attached to words and values
    that wrap across lines, and emits one rectangle per text line (never one big box).
    Returns (matches, unmatched_detections).
    """
    matches, hit = [], set()
    for words in pages:
        owner, chars = [], []
        for wi, w in enumerate(words):
            for ch in _squash(w["text"]):
                chars.append(ch)
                owner.append(wi)
        hay = "".join(chars)

        for di, det in enumerate(detections):
            target = _squash(det["text"])
            if not target:
                continue
            start = 0
            while (idx := hay.find(target, start)) >= 0:
                end = idx + len(target)
                start = idx + 1
                if _edge_inside_word(hay, owner, idx, end):
                    continue
                hit.add(di)
                first, last = owner[idx], owner[end - 1]
                by_line: Dict[Any, List[Word]] = {}
                for w in words[first:last + 1]:
                    by_line.setdefault(w["line"], []).append(w)
                for line_words in by_line.values():
                    matches.append({
                        "text": det["text"], "type": det["type"], "source": det.get("source", ""),
                        "page": line_words[0]["page"],
                        "bbox": [
                            min(w["bbox"][0] for w in line_words), min(w["bbox"][1] for w in line_words),
                            max(w["bbox"][2] for w in line_words), max(w["bbox"][3] for w in line_words),
                        ],
                    })
    unmatched = [d for i, d in enumerate(detections) if i not in hit]
    return _merge_overlaps(matches), unmatched


def _merge_overlaps(matches: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Fuse regions that overlap on the same page (e.g. a name found twice, or nested values)."""
    merged: List[Dict[str, Any]] = []
    for m in matches:
        for other in merged:
            a, b = other["bbox"], m["bbox"]
            if other["page"] == m["page"] and a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                other["bbox"] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                if len(m["text"]) > len(other["text"]):
                    other["text"] = m["text"]
                break
        else:
            merged.append(dict(m, bbox=list(m["bbox"])))
    return merged


def _edge_inside_word(hay: str, owner: List[int], idx: int, end: int) -> bool:
    """True when the match starts/ends in the middle of an alphanumeric run ("Ann" inside "Annual")."""
    if idx > 0 and owner[idx - 1] == owner[idx] and hay[idx - 1].isalnum() and hay[idx].isalnum():
        return True
    if end < len(hay) and owner[end] == owner[end - 1] and hay[end].isalnum() and hay[end - 1].isalnum():
        return True
    return False


def apply_redactions(doc: fitz.Document, matches: List[Dict[str, Any]], labels: bool = False) -> None:
    """Permanently remove the text under each match and paint a black box (optionally labelled)."""
    by_page: Dict[int, List[Dict[str, Any]]] = {}
    for m in matches:
        by_page.setdefault(m["page"], []).append(m)
    for page_no, items in by_page.items():
        page = doc[page_no]
        for m in items:
            rect = fitz.Rect(m["bbox"]) + (-1, -1, 1, 1)
            label = f"[{m['type'].upper()}]" if labels else ""
            if label and rect.width < len(label) * 3.6:  # too narrow to print legibly
                label = ""
            page.add_redact_annot(rect, text=label, fontsize=6, fill=(0, 0, 0), text_color=(1, 1, 1))
        page.apply_redactions()
    _scrub(doc)


def apply_preview(doc: fitz.Document, matches: List[Dict[str, Any]]) -> None:
    """Non-destructive review copy: highlight what would be redacted."""
    for page_no in sorted({m["page"] for m in matches}):
        page = doc[page_no]  # keep the page referenced while annotations are edited
        for m in (m for m in matches if m["page"] == page_no):
            annot = page.add_highlight_annot(fitz.Rect(m["bbox"]))
            annot.set_colors(stroke=(1, 0.85, 0))
            annot.set_info(title="PDF Redactor", content=m["type"])
            annot.update()


def _scrub(doc: fitz.Document) -> None:
    """Drop metadata, embedded files and other places a removed value could survive."""
    doc.set_metadata({})
    try:
        doc.scrub(metadata=True, xml_metadata=True, attached_files=True, embedded_files=True,
                  thumbnails=True, hidden_text=True, redactions=True)
    except Exception:  # scrub is best effort; redaction itself already happened
        pass


def leaked_values(pdf_bytes: bytes, matches: List[Dict[str, Any]]) -> List[str]:
    """Re-read the finished PDF and return redacted values that are still extractable."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    text = _squash("".join(page.get_text() for page in doc))
    doc.close()
    return sorted({m["text"] for m in matches if _squash(m["text"]) in text})
