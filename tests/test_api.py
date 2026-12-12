import json

import requests

from tests.conftest import make_pdf


def post(client, pdf_bytes, **data):
    return client.post("/redact/", files={"file": ("doc.pdf", pdf_bytes, "application/pdf")}, data=data)


def test_redact_end_to_end(client, sample_pdf):
    r = post(client, sample_pdf)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verified_clean"] is True
    assert body["by_type"] == {"credit_card": 1, "email": 1, "national_id": 1, "phone": 1, "person_name": 1}

    pdf = client.get(body["pdf"])
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    import pymupdf
    text = pymupdf.open(stream=pdf.content, filetype="pdf")[0].get_text()
    assert "512-44-8901" not in text and "$4,200.00" in text

    report = client.get(body["report"]).json()
    values = [f["value"] for f in report["findings"]]
    assert all("*" in v for v in values), "values must be masked by default"
    assert "maria.garcia@example.org" not in json.dumps(report)


def test_report_can_include_raw_values(client, sample_pdf, monkeypatch):
    monkeypatch.setenv("REPORT_INCLUDE_VALUES", "true")
    report = client.get(post(client, sample_pdf).json()["report"]).json()
    assert "512-44-8901" in [f["value"] for f in report["findings"]]


def test_type_filter_and_preview_mode(client, sample_pdf):
    body = post(client, sample_pdf, types="email", mode="preview").json()
    assert body["by_type"] == {"email": 1} and body["verified_clean"] is None
    import pymupdf
    preview = pymupdf.open(stream=client.get(body["pdf"]).content, filetype="pdf")
    assert "maria.garcia@example.org" in preview[0].get_text()  # preview does not remove anything


def test_input_validation(client, sample_pdf):
    assert post(client, b"not a pdf").status_code == 400
    assert post(client, sample_pdf, types="nonsense").status_code == 422
    assert post(client, sample_pdf, detector="magic").status_code == 422
    assert post(client, sample_pdf, mode="shred").status_code == 422


def test_upload_limit(client, monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "0")
    assert post(client, make_pdf("hello")).status_code == 413


def test_llm_mode_fails_loudly_when_ollama_down(client, sample_pdf):
    r = post(client, sample_pdf, detector="llm")
    assert r.status_code == 503  # never silently report "nothing found"


def test_hybrid_falls_back_to_patterns_with_warning(client, sample_pdf):
    body = post(client, sample_pdf, detector="hybrid").json()
    assert body["regions"] >= 4
    assert any("LLM unavailable" in w for w in body["warnings"])


def test_hybrid_merges_llm_findings(client, sample_pdf, monkeypatch):
    class Resp:
        def raise_for_status(self): pass
        def json(self):
            return {"response": json.dumps({"sensitive": [
                {"text": "Maria Garcia", "type": "person_name"},
                {"text": "Ghost Person", "type": "person_name"},      # hallucination: not in document
                {"text": "Invoice", "type": "not_a_type"},
            ]})}
    monkeypatch.setattr(requests, "post", lambda *a, **k: Resp())
    body = post(client, sample_pdf, detector="llm", types="person_name").json()
    assert body["by_type"] == {"person_name": 1} and body["values_detected"] == 1


def test_download_rejects_traversal_and_unknown_names(client):
    for name in ("..%2Fetc%2Fpasswd", "secret.txt", "a" * 32 + "_report.json"):
        assert client.get(f"/redact/download/{name}").status_code in (404, 422)


def test_delete_job(client, sample_pdf):
    body = post(client, sample_pdf).json()
    assert client.delete(f"/redact/jobs/{body['job_id']}").json()["deleted"] == 2
    assert client.get(body["pdf"]).status_code == 404
    assert client.delete("/redact/jobs/not-a-job").status_code == 404


def test_api_key(client, sample_pdf, monkeypatch):
    monkeypatch.setenv("API_KEY", "s3cret")
    assert post(client, sample_pdf).status_code == 401
    r = client.post("/redact/", files={"file": ("d.pdf", sample_pdf)}, headers={"X-API-Key": "s3cret"})
    assert r.status_code == 200


def test_health_and_types(client):
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["ollama"]["reachable"] is False
    assert "iban" in client.get("/redact/types").json()["types"]
