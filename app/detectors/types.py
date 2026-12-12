"""Catalogue of sensitive-data types the service can detect."""

ENTITY_TYPES = {
    "person_name": "Full personal names",
    "email": "Email addresses",
    "phone": "Phone numbers (international and national formats)",
    "credit_card": "Payment card numbers (Luhn-validated)",
    "iban": "IBANs (mod-97 validated)",
    "bank_account": "Bank account, routing and sort-code numbers",
    "national_id": "Government identifiers: SSN, UK NINO, tax IDs, national ID numbers",
    "passport": "Passport numbers",
    "date_of_birth": "Dates of birth",
    "address": "Street / postal addresses",
    "ip_address": "IPv4 addresses",
}

DEFAULT_TYPES = tuple(ENTITY_TYPES)


def parse_types(raw):
    """Turn a comma-separated string (or iterable) into a validated tuple of types."""
    if not raw:
        return DEFAULT_TYPES
    items = raw.split(",") if isinstance(raw, str) else raw
    chosen = tuple(dict.fromkeys(t.strip().lower() for t in items if t and t.strip()))
    unknown = [t for t in chosen if t not in ENTITY_TYPES]
    if unknown:
        raise ValueError(f"Unknown type(s): {', '.join(unknown)}. Valid: {', '.join(ENTITY_TYPES)}")
    return chosen or DEFAULT_TYPES
