import pymupdf
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def settings_env(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_PATH", str(tmp_path / "out"))
    monkeypatch.setenv("DETECTOR", "regex")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:9")  # nothing listens here
    monkeypatch.delenv("API_KEY", raising=False)
    return tmp_path


@pytest.fixture()
def client(settings_env):
    from app.main import app
    return TestClient(app)


def make_pdf(*lines, width=595):
    """One-page PDF with one text line per argument."""
    doc = pymupdf.open()
    page = doc.new_page(width=width)
    for i, line in enumerate(lines):
        page.insert_text((50, 60 + i * 20), line, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def sample_pdf():
    return make_pdf(
        "Customer: Maria Garcia",
        "Email: maria.garcia@example.org, Phone: +1 (415) 555-0132",
        "SSN: 512-44-8901  Card: 4111 1111 1111 1111",
        "Invoice total: $4,200.00 due 2025-01-15 (order 20250115)",
    )
