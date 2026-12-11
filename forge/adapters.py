from typing import Any

import httpx

from forge.errors import WorkflowError


def fetch(url: str, urls: list[str], client: httpx.Client) -> bytes:
    target = httpx.URL(url)
    if (
        url not in urls
        or target.scheme != "https"
        or not target.host
        or target.userinfo
        or target.fragment
        or target.port not in (None, 443)
    ):
        raise WorkflowError("source_denied", "The source is not in the configured HTTPS allowlist.")
    try:
        with client.stream(
            "GET",
            target,
            headers={"Accept-Encoding": "identity"},
            timeout=10,
            follow_redirects=False,
        ) as response:
            if not response.is_success:
                raise WorkflowError(
                    "source_http", "The source returned an unsuccessful HTTP response."
                )
            if response.headers.get("Content-Encoding", "identity").casefold() != "identity":
                raise WorkflowError(
                    "source_encoding", "The source returned unsupported compression."
                )
            payload = bytearray()
            for chunk in response.iter_bytes(chunk_size=65536):
                payload.extend(chunk)
                if len(payload) > 1_000_000:
                    raise WorkflowError(
                        "source_size", "The source exceeded the 1 MB response limit."
                    )
            return bytes(payload)
    except httpx.HTTPError as exc:
        raise WorkflowError("source_unavailable", "The source could not be fetched.") from exc


def send_form(url: str, payload: dict[str, Any], execution_id: str, client: httpx.Client) -> int:
    target = httpx.URL(url)
    if target.scheme != "https" or not target.host or target.userinfo or target.fragment:
        raise WorkflowError("delivery_config", "An HTTPS form webhook must be configured.")
    try:
        with client.stream(
            "POST",
            target,
            json=payload,
            headers={"Idempotency-Key": execution_id},
            timeout=10,
            follow_redirects=False,
        ) as response:
            if response.is_success:
                return response.status_code
    except httpx.HTTPError as exc:
        raise WorkflowError(
            "delivery_unknown", "The webhook outcome is unknown. Check the receiver."
        ) from exc
    raise WorkflowError(
        "delivery_unknown", "The webhook returned a non-success status. Check the receiver."
    )
