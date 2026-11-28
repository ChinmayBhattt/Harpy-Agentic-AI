import csv
import io
from typing import Any
from email_validator import EmailNotValidError, validate_email

MAX_CSV_BYTES = 5 * 1024 * 1024  # 5 MB
DANGEROUS_CSV_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_cell(value: str) -> str:
    """Prevent formula injection in exported/imported CSV cells."""
    cleaned = value.strip()
    if cleaned and cleaned[0] in DANGEROUS_CSV_PREFIXES:
        return "'" + cleaned
    return cleaned


def validate_email_address(email: str) -> tuple[bool, str]:
    try:
        info = validate_email(email.strip(), check_deliverability=False)
        return True, info.normalized.lower()
    except EmailNotValidError as exc:
        return False, str(exc)


def parse_contacts_csv(raw_bytes: bytes) -> dict[str, Any]:
    """Parse and validate a CSV upload of contacts."""
    if len(raw_bytes) > MAX_CSV_BYTES:
        raise ValueError("CSV file exceeds maximum size of 5 MB")

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV file must be UTF-8 encoded") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV file has no header row")

    normalized_headers = {h.strip().lower(): h for h in reader.fieldnames if h}
    if "email" not in normalized_headers:
        raise ValueError("CSV must include an 'email' column")

    valid_rows: list[dict[str, Any]] = []
    invalid_rows: list[dict[str, Any]] = []
    seen_emails: set[str] = set()

    for idx, row in enumerate(reader, start=2):
        raw_email = (row.get(normalized_headers["email"]) or "").strip()
        ok, result = validate_email_address(raw_email)
        if not ok:
            invalid_rows.append({"row": idx, "email": raw_email, "reason": result})
            continue
        if result in seen_emails:
            continue
        seen_emails.add(result)

        first_name = (row.get(normalized_headers.get("first_name", "")) or "").strip() or None
        last_name = (row.get(normalized_headers.get("last_name", "")) or "").strip() or None
        if not first_name and "name" in normalized_headers:
            full = (row.get(normalized_headers["name"]) or "").strip()
            if full:
                parts = full.split(" ", 1)
                first_name = parts[0]
                last_name = parts[1] if len(parts) > 1 else None

        company = (row.get(normalized_headers.get("company", "")) or "").strip() or None
        raw_tags = (row.get(normalized_headers.get("tags", "")) or "").strip()
        tags = [t.strip() for t in raw_tags.split(",") if t.strip()] if raw_tags else []

        known_cols = {"email", "first_name", "last_name", "name", "company", "tags"}
        custom_fields = {}
        for norm_k, orig_k in normalized_headers.items():
            if norm_k not in known_cols:
                val = (row.get(orig_k) or "").strip()
                if val:
                    custom_fields[norm_k] = val

        valid_rows.append(
            {
                "email": result,
                "first_name": first_name,
                "last_name": last_name,
                "company": company,
                "tags": tags,
                "custom_fields": custom_fields,
            }
        )

    return {"valid": valid_rows, "invalid": invalid_rows}
