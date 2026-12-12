"""Generate the fictional sample documents in examples/ and redact them with the offline detector.

All people, numbers and addresses are invented. Card, IBAN and IP values are the public
documentation/test values published by payment networks, banks and IANA.

    python scripts/make_samples.py
"""

import sys
from pathlib import Path

import pymupdf as fitz

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.detectors import DEFAULT_TYPES, detect  # noqa: E402
from app.services import pdf  # noqa: E402

OUT = ROOT / "examples"
INK, MUTED, ACCENT = (0.10, 0.12, 0.16), (0.42, 0.45, 0.50), (0.12, 0.28, 0.55)


def draw(spec: dict, path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.draw_rect(fitz.Rect(0, 0, 595, 92), color=None, fill=ACCENT)
    page.insert_text((44, 50), spec["company"], fontname="hebo", fontsize=20, color=(1, 1, 1))
    page.insert_text((44, 72), spec["title"], fontname="helv", fontsize=11, color=(0.85, 0.9, 1))
    page.insert_text((400, 50), spec["ref"], fontname="helv", fontsize=9, color=(0.85, 0.9, 1))

    y = 128
    for heading, rows in spec["sections"]:
        page.insert_text((44, y), heading.upper(), fontname="hebo", fontsize=9, color=ACCENT)
        page.draw_line((44, y + 5), (551, y + 5), color=(0.8, 0.83, 0.88), width=0.8)
        y += 24
        for label, value in rows:
            page.insert_text((44, y), label, fontname="helv", fontsize=10, color=MUTED)
            page.insert_text((190, y), value, fontname="helv", fontsize=10.5, color=INK)
            y += 19
        y += 14
    page.insert_text((44, 806), spec["footer"], fontname="helv", fontsize=8, color=MUTED)
    doc.save(path)
    doc.close()


DOCS = {
    "customer-onboarding": {
        "company": "Northwind Credit Union",
        "title": "Customer Onboarding (KYC) Form",
        "ref": "Ref: KYC-2025-004817",
        "footer": "Northwind Credit Union - Member services - Internal use only. Application received 2025-03-14.",
        "sections": [
            ("Applicant", [
                ("Full name", "Daniel Whitfield"),
                ("Date of birth", "04/22/1987"),
                ("Social Security No.", "512-44-8901"),
                ("Passport No.", "X1234567"),
                ("Occupation", "Mechanical engineer"),
            ]),
            ("Contact", [
                ("Home address", "221 Maple Avenue, Springfield, IL 62704"),
                ("Phone", "+1 (217) 555-0147"),
                ("Email", "daniel.whitfield@example.com"),
                ("Last login IP", "203.0.113.42"),
            ]),
            ("Funding and payment", [
                ("Account number", "00123456789"),
                ("Routing number", "021000021"),
                ("Card on file", "4111 1111 1111 1111"),
                ("Card expiry", "09/2028"),
                ("Opening deposit", "USD 2,500.00"),
            ]),
            ("Account", [
                ("Product", "Everyday Checking Plus"),
                ("Branch", "Springfield Main"),
                ("Application date", "2025-03-14"),
                ("Status", "Pending review"),
            ]),
        ],
    },
    "employee-record": {
        "company": "Brightline Logistics Ltd",
        "title": "Employee Profile and Payroll Record",
        "ref": "Employee ID: EMP-20418",
        "footer": "Brightline Logistics Ltd - People Operations - Confidential. Generated 2025-06-02.",
        "sections": [
            ("Employee", [
                ("Name", "Aisha Rahman"),
                ("Date of birth", "11 September 1991"),
                ("National Insurance No.", "AB 12 34 56 C"),
                ("Role", "Operations Analyst"),
                ("Start date", "2022-01-17"),
            ]),
            ("Contact", [
                ("Address", "14 Elmwood Road, Manchester M1 4BT"),
                ("Mobile", "+44 20 7946 0958"),
                ("Work email", "aisha.rahman@example.co.uk"),
            ]),
            ("Payroll", [
                ("Bank (IBAN)", "GB82 WEST 1234 5698 7654 32"),
                ("Sort code", "20-00-00"),
                ("Account number", "55779911"),
                ("Annual salary", "GBP 48,500.00"),
                ("Pay schedule", "Monthly, last working day"),
            ]),
            ("Benefits", [
                ("Pension plan", "Workplace Pension - 5% / 3%"),
                ("Annual leave", "27 days"),
                ("Expense total (May)", "GBP 312.40"),
            ]),
        ],
    },
}


def main() -> None:
    OUT.mkdir(exist_ok=True)
    settings = Settings()
    for name, spec in DOCS.items():
        src = OUT / f"{name}.pdf"
        draw(spec, src)

        doc = pdf.open_pdf(src.read_bytes())
        pages = pdf.extract_words(doc)
        found, _ = detect(pdf.build_text(pages), DEFAULT_TYPES, "regex", settings)
        matches, _ = pdf.find_matches(pages, found)
        pdf.apply_redactions(doc, matches, labels=True)
        out = OUT / f"{name}_redacted.pdf"
        doc.save(out, garbage=3, deflate=True)
        assert not pdf.leaked_values(out.read_bytes(), matches), "redacted value still extractable"
        doc.close()

        preview = fitz.open(out)[0].get_pixmap(matrix=fitz.Matrix(1.6, 1.6))
        preview.save(OUT / f"{name}_redacted.png")
        print(f"{name}: {len(matches)} regions redacted")


if __name__ == "__main__":
    main()
