"""End-to-end job: extract -> detect -> match -> redact -> verify -> save."""

from collections import Counter
from datetime import datetime, timezone

from app.config import Settings
from app.detectors import detect
from app.services import pdf, storage


def mask(value: str) -> str:
    """Partially hide a value so reports are safe to share by default."""
    v = value.strip()
    if len(v) <= 4:
        return "*" * len(v)
    return v[0] + "*" * (len(v) - 3) + v[-2:]


def process(data: bytes, filename: str, types, detector: str, mode: str, labels: bool, settings: Settings) -> dict:
    doc = pdf.open_pdf(data)
    pages = pdf.extract_words(doc)
    warnings = []
    scanned = pdf.blank_pages(doc, pages)
    if scanned:
        warnings.append(f"No selectable text on page(s) {', '.join(map(str, scanned))} (scanned images are not OCR'd)")

    detections, det_warnings = detect(pdf.build_text(pages), types, detector, settings)
    warnings += det_warnings
    matches, unmatched = pdf.find_matches(pages, detections)

    job_id = storage.new_job_id()
    verified = None
    if mode == "preview":
        pdf.apply_preview(doc, matches)
        out = doc.tobytes(garbage=3, deflate=True)
        pdf_name = storage.save(settings, job_id, "preview.pdf", out)
    else:
        pdf.apply_redactions(doc, matches, labels=labels)
        out = doc.tobytes(garbage=3, deflate=True)
        leaks = pdf.leaked_values(out, matches)
        verified = not leaks
        if leaks:
            warnings.append(f"{len(leaks)} redacted value(s) are still extractable from the output")
        pdf_name = storage.save(settings, job_id, "redacted.pdf", out)
    doc.close()

    by_type = dict(Counter(m["type"] for m in matches))
    report = {
        "job_id": job_id,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_filename": filename,
        "options": {"detector": detector, "types": list(types), "mode": mode, "labels": labels},
        "summary": {
            "pages": len(pages),
            "values_detected": len(detections),
            "values_unmatched": len(unmatched),
            "regions_redacted" if mode == "redact" else "regions_highlighted": len(matches),
            "by_type": by_type,
            "verified_clean": verified,
        },
        "findings": [
            {
                "type": m["type"], "page": m["page"] + 1, "bbox": [round(x, 1) for x in m["bbox"]],
                "source": m["source"],
                "value": m["text"] if settings.report_include_values else mask(m["text"]),
            }
            for m in matches
        ],
        "warnings": warnings,
    }
    report_name = storage.save_report(settings, job_id, report)

    return {
        "job_id": job_id,
        "mode": mode,
        "pdf": f"/redact/download/{pdf_name}",
        "report": f"/redact/download/{report_name}",
        "pages": len(pages),
        "values_detected": len(detections),
        "values_unmatched": len(unmatched),
        "regions": len(matches),
        "by_type": by_type,
        "verified_clean": verified,
        "warnings": warnings,
    }
