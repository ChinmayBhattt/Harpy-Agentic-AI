import html
import re
from typing import Any, Optional

VAR_PATTERN = re.compile(r"\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}")


def extract_variables(text: str) -> list[str]:
    """Return unique sorted variable names found in {{var}} placeholders."""
    if not text:
        return []
    return sorted(set(VAR_PATTERN.findall(text)))


def render_template_string(
    template: str,
    variables: dict[str, Any],
    escape_html: bool = False,
) -> str:
    """Replace {{var}} placeholders with values from variables dict."""
    if not template:
        return ""

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        val = variables.get(key)
        if val is None:
            return ""
        text = str(val)
        return html.escape(text) if escape_html else text

    return VAR_PATTERN.sub(_replace, template)


def build_contact_variables(
    email: str,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    company: Optional[str] = None,
    custom_fields: Optional[dict[str, Any]] = None,
    extra: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    full_name = " ".join(p for p in [first_name, last_name] if p).strip() or email.split("@")[0]
    merged: dict[str, Any] = {
        "email": email,
        "first_name": first_name or "",
        "last_name": last_name or "",
        "name": full_name,
        "company": company or "",
    }
    if custom_fields:
        merged.update(custom_fields)
    if extra:
        merged.update(extra)
    return merged


def append_unsubscribe_footer(html_body: str, unsubscribe_url: str) -> str:
    """Append a clean unsubscribe footer if {{unsubscribe_url}} is not already present."""
    if unsubscribe_url in html_body:
        return html_body
    footer = (
        '<div style="margin-top:32px;padding-top:16px;border-top:1px solid #e5e7eb;'
        'font-size:12px;color:#6b7280;text-align:center;">'
        f'You received this email because you subscribed. '
        f'<a href="{html.escape(unsubscribe_url)}" style="color:#4f46e5;text-decoration:underline;">'
        f'Unsubscribe</a></div>'
    )
    if "</body>" in html_body.lower():
        idx = html_body.lower().rfind("</body>")
        return html_body[:idx] + footer + html_body[idx:]
    return html_body + footer
