"""Deterministic, offline detectors: validated patterns plus label-anchored fields."""

import re

# --- validators ---------------------------------------------------------------

def luhn_ok(digits: str) -> bool:
    total, flip = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if flip:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
        flip = not flip
    return total % 10 == 0


def iban_ok(value: str) -> bool:
    s = value.replace(" ", "").upper()
    if not 15 <= len(s) <= 34 or not s.isalnum():
        return False
    rearranged = s[4:] + s[:4]
    return int("".join(str(int(c, 36)) for c in rearranged)) % 97 == 1


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


# --- patterns -----------------------------------------------------------------

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")

CARD = re.compile(
    r"(?<![\d-])(?:\d{4}(?:[ -]\d{4}){3}|3[47]\d{2}[ -]\d{6}[ -]\d{5}|\d{13,19})(?![\d-])"
)

IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")

SSN = re.compile(r"(?<![\d-])(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}(?![\d-])")
NINO = re.compile(r"\b[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z] ?\d{2} ?\d{2} ?\d{2} ?[A-D]\b")

PHONE = [
    re.compile(r"(?<![\w+])\+\d{1,3}[ .-]?\(?\d{1,4}\)?(?:[ .-]?\d{2,4}){2,4}(?!\d)"),
    re.compile(r"(?<![\w+])\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)"),
    re.compile(r"(?<![\w+])0\d{2,4} \d{3,4} \d{3,4}(?!\d)"),
]

IPV4 = re.compile(
    r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"
)

ADDRESS = re.compile(
    r"\b\d{1,5}\s+(?:[A-Z][A-Za-z.'-]*\s){1,3}"
    r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Court|Ct|Way|Place|Pl|Terrace|Square)\b\.?"
    r"(?:,?\s*(?:Apt|Suite|Unit|Flat|#)\.?\s*\w+)?"
    r"(?:,\s*[A-Z][A-Za-z.' -]+?)?"
    r"(?:,?\s+(?:[A-Z]{2}\s+\d{5}(?:-\d{4})?|[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}))?(?=[\s,.;]|$)"
)

# Label-anchored fields: the first capture group is the sensitive value.
NAME_LABEL = re.compile(
    r"(?:(?i:(?:full\s+|first\s+|last\s+)?name)\s*[:\-]?|"
    r"(?i:employee|customer|patient|client|account\s+holder|card\s*holder|beneficiary)\s*[:\-])"
    r"\s*([A-Z][a-z'’-]+(?: [A-Z][a-z'’-]+){1,3})\b"
)
NAME_STOPWORDS = {"of", "number", "details", "information", "address", "type", "and", "profile", "record", "form"}
NAME_BLOCKLIST = ("company", "business", "file", "user", "product", "bank", "project", "trade", "brand", "legal")

ID_LABEL = re.compile(
    r"(?i:national\s*id(?:entity)?(?:\s*(?:no|number))?|tax\s*(?:id|number)|tin|sin|ssn|nin|"
    r"social\s*security(?:\s*(?:no|number))?|id\s*card(?:\s*(?:no|number))?)\.?"
    r"\s*[:#]?\s*((?=[A-Z0-9 -]*\d)[A-Z0-9][A-Z0-9-]{4,}(?: \d{2,4}){0,3})"
)
PASSPORT_LABEL = re.compile(
    r"(?i:passport)(?:\s*(?i:no|number|#)\.?)?\s*[:#]?\s*((?=[A-Z0-9]*\d)[A-Z0-9]{6,9})\b"
)
DOB_LABEL = re.compile(
    r"(?i:date\s+of\s+birth|birth\s*date|d\.?o\.?b\.?|born)\s*[:\-]?\s*"
    r"(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]{3,9}\.?\s+\d{4}|[A-Za-z]{3,9}\.?\s+\d{1,2},?\s+\d{4})"
)
ACCOUNT_LABEL = re.compile(
    r"(?i:(?:bank\s+)?account\s*(?:no|number|num|#)?|acct\.?\s*(?:no|#)?|routing\s*(?:no|number|#)?|sort\s*code)\.?"
    r"\s*[:#]?\s*(\d{2,}(?:[ -]\d{2,}){0,3})"
)

DATE_LIKE = re.compile(r"^\d{4}-\d{2}-\d{2}$|^\d{1,2}[/.]\d{1,2}[/.]\d{2,4}$")


def _iter(pattern, text, group=0):
    for m in pattern.finditer(text):
        yield m.group(group).strip(), m.start(group)


def detect_patterns(text: str, types):
    """Return [{"text", "type", "source"}] for the requested types. Duplicate values are merged."""
    want = set(types)
    found = []

    def add(value, kind):
        if kind in want and value:
            found.append({"text": value, "type": kind, "source": "regex"})

    for v, _ in _iter(EMAIL, text):
        add(v, "email")
    for v, _ in _iter(CARD, text):
        d = _digits(v)
        if 13 <= len(d) <= 19 and luhn_ok(d) and d[0] in "23456":
            add(v, "credit_card")
    for m in IBAN.finditer(text):
        tokens = m.group(0).split(" ")
        for k in range(len(tokens), 2, -1):
            if iban_ok("".join(tokens[:k])):
                add(" ".join(tokens[:k]), "iban")
                break
    for v, _ in _iter(SSN, text):
        add(v, "national_id")
    for v, _ in _iter(NINO, text):
        add(v, "national_id")
    for pat in PHONE:
        for v, _ in _iter(pat, text):
            if 8 <= len(_digits(v)) <= 15 and not DATE_LIKE.match(v):
                add(v, "phone")
    for v, _ in _iter(IPV4, text):
        add(v, "ip_address")
    for v, _ in _iter(ADDRESS, text):
        add(v, "address")
    for m in NAME_LABEL.finditer(text):
        before = text[max(0, m.start() - 12):m.start()].lower()
        words = {w.lower() for w in m.group(1).split()}
        if not before.rstrip().endswith(NAME_BLOCKLIST) and not words & NAME_STOPWORDS:
            add(m.group(1).strip(), "person_name")
    for v, _ in _iter(ID_LABEL, text, 1):
        add(v, "national_id")
    for v, _ in _iter(PASSPORT_LABEL, text, 1):
        add(v, "passport")
    for v, _ in _iter(DOB_LABEL, text, 1):
        add(v, "date_of_birth")
    for v, _ in _iter(ACCOUNT_LABEL, text, 1):
        add(v, "bank_account")

    return _dedupe(found)


# When two types claim the same value, the earlier one wins (stricter validators first).
_PRIORITY = ["credit_card", "iban", "email", "national_id", "passport", "date_of_birth",
             "bank_account", "ip_address", "phone", "address", "person_name"]


def _dedupe(items):
    items = sorted(items, key=lambda i: _PRIORITY.index(i["type"]))
    seen, out = {}, []
    for it in items:
        key = re.sub(r"[\s-]", "", it["text"]).lower()
        if key in seen:
            continue
        seen[key] = True
        out.append(it)
    return out
