import pytest

from app.detectors import parse_types
from app.detectors.patterns import detect_patterns, iban_ok, luhn_ok
from app.detectors.types import DEFAULT_TYPES


def found(text, types=DEFAULT_TYPES):
    return {(d["type"], d["text"]) for d in detect_patterns(text, types)}


def test_validators():
    assert luhn_ok("4111111111111111") and not luhn_ok("4111111111111112")
    assert iban_ok("GB82 WEST 1234 5698 7654 32") and not iban_ok("GB82 WEST 1234 5698 7654 33")


@pytest.mark.parametrize("text,kind,value", [
    ("mail me: jo.smith+tag@mail.example.co.uk.", "email", "jo.smith+tag@mail.example.co.uk"),
    ("Card 4111 1111 1111 1111 exp", "credit_card", "4111 1111 1111 1111"),
    ("Amex 3782 822463 10005", "credit_card", "3782 822463 10005"),
    ("IBAN DE89 3704 0044 0532 0130 00 Bank", "iban", "DE89 3704 0044 0532 0130 00"),
    ("SSN 512-44-8901", "national_id", "512-44-8901"),
    ("NINO AB 12 34 56 C", "national_id", "AB 12 34 56 C"),
    ("Call +44 20 7946 0958 now", "phone", "+44 20 7946 0958"),
    ("Call (415) 555-0132", "phone", "(415) 555-0132"),
    ("host 203.0.113.42 ok", "ip_address", "203.0.113.42"),
    ("Passport No: X1234567", "passport", "X1234567"),
    ("Date of birth: 04/22/1987", "date_of_birth", "04/22/1987"),
    ("DOB 11 September 1991", "date_of_birth", "11 September 1991"),
    ("Account number: 00123456789", "bank_account", "00123456789"),
    ("Name: Aisha Rahman", "person_name", "Aisha Rahman"),
    ("Lives at 221 Maple Avenue, Springfield, IL 62704", "address", "221 Maple Avenue, Springfield, IL 62704"),
])
def test_detects(text, kind, value):
    assert (kind, value) in found(text)


@pytest.mark.parametrize("text", [
    "Total $4,200.00 on 2025-01-15",
    "Order 20250115 shipped 15/01/2025",
    "Card 4111 1111 1111 1112",          # fails Luhn
    "Version 1.2.3.4567",                 # not an IPv4
    "Company name: Acme Holdings",        # blocklisted label
    "Name of Account Holder",             # header, not a person
    "Employee Profile and Payroll Record",
])
def test_ignores(text):
    assert found(text) == set()


def test_type_filter():
    assert found("a@b.com 512-44-8901", ["email"]) == {("email", "a@b.com")}


def test_parse_types():
    assert parse_types("") == DEFAULT_TYPES
    assert parse_types("Email, phone") == ("email", "phone")
    with pytest.raises(ValueError):
        parse_types("email,bogus")
