import asyncio
import logging
from typing import Any, Optional
import httpx
from app.config import get_settings

logger = logging.getLogger(__name__)

RESEND_API_BASE = "https://api.resend.com"


class ResendError(Exception):
    """Raised when Resend API returns a non-retryable or exhausted error."""

    def __init__(self, message: str, status_code: Optional[int] = None, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class ResendService:
    """Server-side Resend API client with rate limiting, retries, and idempotency."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._last_request_ts: float = 0.0
        self._lock = asyncio.Lock()

    @property
    def is_configured(self) -> bool:
        key = self.settings.RESEND_API_KEY.strip()
        return bool(key and not key.startswith("re_your_"))

    async def _respect_rate_limit(self, rate_limit_per_sec: Optional[int] = None) -> None:
        limit = max(1, rate_limit_per_sec or self.settings.RESEND_RATE_LIMIT_PER_SEC)
        min_interval = 1.0 / limit
        async with self._lock:
            loop = asyncio.get_running_loop()
            now = loop.time()
            elapsed = now - self._last_request_ts
            if elapsed < min_interval:
                await asyncio.sleep(min_interval - elapsed)
            self._last_request_ts = loop.time()

    def _headers(self, idempotency_key: Optional[str] = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.settings.RESEND_API_KEY}",
            "Content-Type": "application/json",
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    async def send_email(
        self,
        *,
        to: str | list[str],
        subject: str,
        html: str,
        text: Optional[str] = None,
        from_email: Optional[str] = None,
        reply_to: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        tags: Optional[list[dict[str, str]]] = None,
        rate_limit_per_sec: Optional[int] = None,
        max_retries: int = 3,
    ) -> dict[str, Any]:
        """Send a single email via Resend with exponential backoff and idempotency."""
        if not self.is_configured:
            raise ResendError(
                "RESEND_API_KEY is not configured on the server. Set it in backend .env.",
                status_code=503,
                retryable=False,
            )

        payload: dict[str, Any] = {
            "from": from_email or self.settings.RESEND_FROM_EMAIL,
            "to": [to] if isinstance(to, str) else to,
            "subject": subject,
            "html": html,
        }
        if text:
            payload["text"] = text
        if reply_to:
            payload["reply_to"] = reply_to
        if tags:
            payload["tags"] = tags

        attempt = 0
        while True:
            attempt += 1
            await self._respect_rate_limit(rate_limit_per_sec)
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    resp = await client.post(
                        f"{RESEND_API_BASE}/emails",
                        headers=self._headers(idempotency_key),
                        json=payload,
                    )
                if resp.status_code in (200, 201):
                    return resp.json()

                retryable = resp.status_code in (429, 500, 502, 503, 504)
                detail = resp.text
                try:
                    err_json = resp.json()
                    if isinstance(err_json, dict) and err_json.get("message"):
                        detail = str(err_json["message"])
                except Exception:
                    pass
                if retryable and attempt <= max_retries:
                    backoff = min(2 ** attempt, 16)
                    logger.warning(
                        "Resend API transient error (%s), retrying in %ss (attempt %s/%s)",
                        resp.status_code,
                        backoff,
                        attempt,
                        max_retries,
                    )
                    await asyncio.sleep(backoff)
                    continue
                raise ResendError(
                    f"Resend API error {resp.status_code}: {detail}",
                    status_code=resp.status_code,
                    retryable=retryable,
                )
            except httpx.RequestError as exc:
                if attempt <= max_retries:
                    backoff = min(2 ** attempt, 16)
                    logger.warning("Resend network error: %s. Retrying in %ss", exc, backoff)
                    await asyncio.sleep(backoff)
                    continue
                raise ResendError(f"Resend network error: {exc}", retryable=True) from exc

    async def send_batch(
        self,
        *,
        emails: list[dict[str, Any]],
        idempotency_key: Optional[str] = None,
        rate_limit_per_sec: Optional[int] = None,
        max_retries: int = 3,
    ) -> dict[str, Any]:
        """Send up to 100 emails in one batch via Resend /emails/batch."""
        if not self.is_configured:
            raise ResendError(
                "RESEND_API_KEY is not configured on the server. Set it in backend .env.",
                status_code=503,
                retryable=False,
            )
        if not emails:
            return {"data": []}
        if len(emails) > 100:
            raise ValueError("Resend batch endpoint supports at most 100 emails per request")

        attempt = 0
        while True:
            attempt += 1
            await self._respect_rate_limit(rate_limit_per_sec)
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.post(
                        f"{RESEND_API_BASE}/emails/batch",
                        headers=self._headers(idempotency_key),
                        json=emails,
                    )
                if resp.status_code in (200, 201):
                    return resp.json()

                retryable = resp.status_code in (429, 500, 502, 503, 504)
                if retryable and attempt <= max_retries:
                    backoff = min(2 ** attempt, 16)
                    await asyncio.sleep(backoff)
                    continue
                raise ResendError(
                    f"Resend batch API error {resp.status_code}: {resp.text}",
                    status_code=resp.status_code,
                    retryable=retryable,
                )
            except httpx.RequestError as exc:
                if attempt <= max_retries:
                    await asyncio.sleep(min(2 ** attempt, 16))
                    continue
                raise ResendError(f"Resend network error: {exc}", retryable=True) from exc

    async def get_domains(self) -> dict[str, Any]:
        """Fetch verified sending domains from Resend (never returns API key)."""
        if not self.is_configured:
            return {"configured": False, "domains": []}
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{RESEND_API_BASE}/domains",
                headers=self._headers(),
            )
        if resp.status_code == 200:
            data = resp.json()
            return {"configured": True, "domains": data.get("data", [])}
        return {"configured": True, "domains": [], "error": f"HTTP {resp.status_code}"}


resend_service = ResendService()
