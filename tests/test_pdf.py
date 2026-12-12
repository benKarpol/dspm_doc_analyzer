import pymupdf

from app.services import pdf
from tests.conftest import make_pdf


def run(data, detections, labels=False):
    doc = pdf.open_pdf(data)
    pages = pdf.extract_words(doc)
    matches, unmatched = pdf.find_matches(pages, detections)
    pdf.apply_redactions(doc, matches, labels=labels)
    return doc, matches, unmatched


def text_of(doc):
    return "".join(p.get_text() for p in doc)


def test_redaction_removes_text_not_just_paints():
    doc, matches, _ = run(make_pdf("Contact: john@example.com, thanks"), [{"text": "john@example.com", "type": "email"}])
    assert len(matches) == 1
    assert "john@example.com" not in text_of(doc)
    assert "Contact" in text_of(doc) and "thanks" in text_of(doc)


def test_punctuation_attached_to_word_still_matches():
    _, matches, _ = run(make_pdf("write to bob@example.com, please"), [{"text": "bob@example.com", "type": "email"}])
    assert len(matches) == 1


def test_multi_word_value_and_case_insensitive():
    _, matches, _ = run(make_pdf("Patient: JOHN   SMITH admitted"), [{"text": "John Smith", "type": "person_name"}])
    assert len(matches) == 1


def test_value_wrapping_over_two_lines_gets_one_box_per_line():
    _, matches, _ = run(make_pdf("Address: 12 Oak Street,", "Springfield IL 62704 end"),
                        [{"text": "12 Oak Street, Springfield IL 62704", "type": "address"}])
    assert len(matches) == 2
    assert matches[0]["bbox"][3] < matches[1]["bbox"][1] + 1  # separate rows, not one tall box


def test_no_match_inside_longer_word():
    _, matches, unmatched = run(make_pdf("Annual report"), [{"text": "Ann", "type": "person_name"}])
    assert matches == [] and len(unmatched) == 1


def test_every_occurrence_is_redacted():
    doc, matches, _ = run(make_pdf("x 123-45-6789 y", "again 123-45-6789"), [{"text": "123-45-6789", "type": "national_id"}])
    assert len(matches) == 2 and "123-45-6789" not in text_of(doc)


def test_leak_check_and_metadata_scrub():
    src = pymupdf.open(stream=make_pdf("secret@example.com"), filetype="pdf")
    src.set_metadata({"author": "Jane Doe"})
    doc = pdf.open_pdf(src.tobytes())
    pages = pdf.extract_words(doc)
    matches, _ = pdf.find_matches(pages, [{"text": "secret@example.com", "type": "email"}])
    assert pdf.leaked_values(doc.tobytes(), matches) == ["secret@example.com"]  # not redacted yet
    pdf.apply_redactions(doc, matches)
    out = doc.tobytes()
    assert pdf.leaked_values(out, matches) == []
    assert not pymupdf.open(stream=out, filetype="pdf").metadata.get("author")


def test_open_pdf_rejects_garbage():
    for bad in (b"hello", b"%PDF-1.4 broken"):
        try:
            pdf.open_pdf(bad)
        except ValueError:
            continue
        raise AssertionError("expected ValueError")
