# PDF Redactor

[![CI](https://github.com/benKarpol/dspm_doc_analyzer/actions/workflows/ci.yml/badge.svg)](https://github.com/benKarpol/dspm_doc_analyzer/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

A self-hosted service that finds personal and financial data in PDFs and **permanently removes it**, using validated pattern detectors and, optionally, a local LLM through [Ollama](https://ollama.com). No document text is sent to a cloud AI provider.

![A customer onboarding form with sensitive fields blacked out and labelled](examples/customer-onboarding_redacted.png)

Only the sensitive fields are removed; names of products, dates, amounts and reference numbers stay readable. The original and redacted files are in [`examples/`](examples) (all data is fictional).

## Features

- **Two detection engines, one pipeline**
  - *Patterns* (offline, deterministic): Luhn-checked card numbers, mod-97 IBANs, emails, international phone formats, US SSN, UK NINO, IPv4, plus label-anchored fields (passport, date of birth, account/routing/sort code, tax and national IDs, names, street addresses).
  - *LLM* (Ollama): catches what patterns cannot, such as free-text names and addresses. Output is validated: unknown types and values that do not literally appear in the document are discarded.
  - *Hybrid* (default): runs both and merges the results. If Ollama is down it falls back to patterns and says so in the response; `llm` mode fails with `503` rather than reporting a falsely clean document.
- **Real redaction**: text under each box is removed from the PDF (not just covered), metadata and embedded files are scrubbed, and the output is re-read to **verify** no redacted value is still extractable.
- **Accurate placement**: matching ignores case and whitespace, handles punctuation glued to words and values wrapping across lines (one box per line), and will not match inside longer words.
- **Options per request**: choose data types, detector, `redact` or `preview` (highlight only) mode, and optional `[TYPE]` labels on the boxes.
- **Safe by default**: reports mask detected values (`j*************om`); the output directory is not served statically; downloads only accept generated file names; uploads are size-limited; files expire after 24 h and can be deleted per job; optional API-key auth.
- Web UI, OpenAPI docs, Docker image, and a test suite that runs without Ollama.

Detected types: `person_name`, `email`, `phone`, `credit_card`, `iban`, `bank_account`, `national_id`, `passport`, `date_of_birth`, `address`, `ip_address`.

## Quick start

```bash
git clone https://github.com/benKarpol/dspm_doc_analyzer.git
cd dspm_doc_analyzer
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app
```

Open <http://localhost:8000>. This works immediately in patterns-only mode. For LLM detection, also run:

```bash
ollama pull qwen2.5:7b
```

Or with Docker (reaches Ollama on the host):

```bash
docker compose up --build
```

## API

```bash
curl -s -F file=@examples/employee-record.pdf \
     -F detector=hybrid -F types=email,phone,iban -F labels=true \
     http://localhost:8000/redact/
```

```json
{
  "job_id": "5c1f…",
  "mode": "redact",
  "pdf": "/redact/download/5c1f…_redacted.pdf",
  "report": "/redact/download/5c1f…_report.json",
  "pages": 1,
  "regions": 3,
  "by_type": {"iban": 1, "phone": 1, "email": 1},
  "verified_clean": true,
  "warnings": []
}
```

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/redact/` | Form fields: `file`, `detector` (`regex`/`llm`/`hybrid`), `types`, `mode` (`redact`/`preview`), `labels` |
| `GET` | `/redact/types` | Detectable types and detector modes |
| `POST` | `/redact/validate` | Check a PDF is readable; reports scanned pages |
| `GET` | `/redact/download/{file}` | Download a generated PDF or report |
| `DELETE` | `/redact/jobs/{job_id}` | Delete a job's files |
| `GET` | `/health` | Version, Ollama reachability, storage usage |

Interactive docs are at `/docs`.

## Configuration

Environment variables (see [`.env.example`](.env.example)):

| Variable | Default | Meaning |
| --- | --- | --- |
| `DETECTOR` | `hybrid` | Default engine: `regex`, `llm`, `hybrid` |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | `http://localhost:11434` / `qwen2.5:7b` | LLM backend |
| `OLLAMA_TIMEOUT` | `120` | Seconds per LLM request |
| `STORAGE_PATH` | `output` | Where results are written |
| `RETENTION_HOURS` | `24` | Auto-delete age (`0` = keep) |
| `MAX_UPLOAD_SIZE_MB` | `25` | Upload limit |
| `REPORT_INCLUDE_VALUES` | `false` | Store raw values in reports instead of masked ones |
| `API_KEY` | empty | If set, `/redact/*` requires header `X-API-Key` |
| `CORS_ORIGINS` | empty | Comma-separated allowed origins |

## How it works

```
PDF → words + coordinates (PyMuPDF) → detectors (patterns / Ollama) → locate every occurrence
    → redact + scrub metadata → re-extract text to verify → save PDF + masked JSON report
```

```
app/
  detectors/   patterns.py (validators, regexes), llm.py (Ollama client), types.py
  services/    pdf.py (extract, match, redact), pipeline.py, storage.py
  routers/     redact.py, health.py
  static/      web UI
scripts/make_samples.py   regenerates examples/
tests/                    pytest suite (no Ollama or network needed)
```

## Development

```bash
pip install -r requirements-dev.txt
pytest
python scripts/make_samples.py   # regenerate the example PDFs
```

## Limitations and security notes

- This is a portfolio-grade tool, **not a certified DLP product**. Detection can miss data or flag the wrong text; review every output.
- **No OCR**: scanned or image-only pages are not analysed (the response warns when it sees them). Password-protected PDFs are rejected.
- Pattern rules cover common US/UK/EU formats; other national ID formats rely on the LLM or on labels such as "Tax ID:".
- The LLM path is covered by unit tests with a mocked Ollama; accuracy depends on the model you choose.
- There are no user accounts. Keep the service on localhost or behind your own authentication and TLS, and treat the original files and (if enabled) raw-value reports as sensitive.

## License

[MIT](LICENSE) © Ben Karpol
