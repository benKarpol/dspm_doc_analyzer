"""Redaction endpoints."""

import hmac

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.config import Settings, get_settings
from app.detectors import ENTITY_TYPES, MODES, LLMUnavailable, parse_types
from app.services import pdf, pipeline, storage


def require_api_key(x_api_key: str = Header(default=""), settings: Settings = Depends(get_settings)):
    if settings.api_key and not hmac.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(401, "Missing or invalid X-API-Key")


router = APIRouter(prefix="/redact", tags=["Redaction"], dependencies=[Depends(require_api_key)])


async def _read_pdf(file: UploadFile, settings: Settings) -> bytes:
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File too large (max {settings.max_upload_mb} MB)")
    return data


@router.get("/types", summary="List detectable data types and detector modes")
def list_types():
    return {"types": ENTITY_TYPES, "detectors": list(MODES)}


@router.post("/", summary="Detect and redact sensitive data in a PDF")
async def redact(
    file: UploadFile = File(..., description="Text-based PDF"),
    detector: str = Form(None, description="regex | llm | hybrid (default from server config)"),
    types: str = Form("", description="Comma-separated types; empty = all"),
    mode: str = Form("redact", description="redact = permanent removal, preview = highlight only"),
    labels: bool = Form(False, description="Print [TYPE] labels on the black boxes"),
    settings: Settings = Depends(get_settings),
):
    if mode not in ("redact", "preview"):
        raise HTTPException(422, "mode must be 'redact' or 'preview'")
    try:
        chosen = parse_types(types)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    detector = (detector or settings.detector).lower()
    if detector not in MODES:
        raise HTTPException(422, f"detector must be one of: {', '.join(MODES)}")

    data = await _read_pdf(file, settings)
    storage.purge_expired(settings)
    try:
        # Plain def work runs in a thread so slow LLM calls never block the event loop.
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(
            pipeline.process, data, file.filename or "document.pdf", chosen, detector, mode, labels, settings
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except LLMUnavailable as exc:
        raise HTTPException(503, f"LLM detector unavailable: {exc}")


@router.post("/validate", summary="Check that a file is a readable PDF")
async def validate(file: UploadFile = File(...), settings: Settings = Depends(get_settings)):
    data = await _read_pdf(file, settings)
    try:
        doc = pdf.open_pdf(data)
    except ValueError as exc:
        return {"valid": False, "message": str(exc)}
    pages = pdf.extract_words(doc)
    return {"valid": True, "pages": len(doc), "words": sum(map(len, pages)),
            "scanned_pages": pdf.blank_pages(doc, pages)}


@router.get("/download/{filename}", summary="Download a generated PDF or report")
def download(filename: str, settings: Settings = Depends(get_settings)):
    path = storage.resolve(settings, filename)
    if path is None:
        raise HTTPException(404, "File not found")
    media = "application/json" if filename.endswith(".json") else "application/pdf"
    return FileResponse(path, media_type=media, filename=filename)


@router.delete("/jobs/{job_id}", summary="Delete all files of a job")
def delete_job(job_id: str, settings: Settings = Depends(get_settings)):
    removed = storage.delete_job(settings, job_id)
    if not removed:
        raise HTTPException(404, "Job not found")
    return {"deleted": removed}
