from __future__ import annotations

import sys
import time
from typing import Any
from urllib.parse import quote

import requests

from .crypto import decode_json_response, encode_request
from .errors import IHourExportError

APP_ID = "IHOR-7.5.1"
LOGIN_URL = "https://icity-sync-a.2q10.com/api/v1/users/sign_in"
SYNC_URL = "https://clsync-ibtr.2q10.com/api/commits.json"


def base_headers(auth_token: str = "", locale: str = "en", device: str = "android-Python-Windows") -> dict[str, str]:
    return {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "IC-Device": quote(device, safe=""),
        "IC-Locale": locale,
        "IC-App": APP_ID,
        "IC-Auth-App": APP_ID,
        "IC-Auth-Token": auth_token or "",
        "User-Agent": "okhttp/4.12.0",
    }


def post_wrapped(
    session: requests.Session,
    url: str,
    *,
    label: str,
    response_header: str,
    payload: Any,
    auth_token: str = "",
    locale: str = "en",
    extra_headers: dict[str, str] | None = None,
    timeout: int = 45,
) -> tuple[Any, str, requests.Response]:
    post_at = int(time.time())
    headers = base_headers(auth_token=auth_token, locale=locale)
    headers["IC-Post-At"] = str(post_at)
    headers["IC-Post-Z"] = "1"
    if extra_headers:
        headers.update(extra_headers)
    response = session.post(url, data=encode_request(label, payload, post_at), headers=headers, timeout=timeout)
    decoded, text = decode_json_response(response, label, response_header)
    if response.status_code >= 400:
        raise IHourExportError(f"HTTP {response.status_code} from {url}: {text}")
    return decoded, text, response


def find_auth_token(response: Any) -> str | None:
    if isinstance(response, dict):
        for key in ("auth_token", "authToken", "token"):
            value = response.get(key)
            if isinstance(value, str) and value:
                return value
        for value in response.values():
            found = find_auth_token(value)
            if found:
                return found
    elif isinstance(response, list):
        for value in response:
            found = find_auth_token(value)
            if found:
                return found
    return None


def sign_in(
    session: requests.Session,
    email: str,
    password: str,
    *,
    locale: str,
    device_uuid: str,
    device_name: str,
    pro_hint: bool,
) -> tuple[str, Any]:
    payload = {
        "user": {"login": email, "password": password},
        "device": {
            "device_model": "Android",
            "device_uuid": device_uuid,
            "client_info": {"pro": pro_hint},
            "device_name": device_name,
        },
    }
    decoded, _text, _response = post_wrapped(
        session,
        LOGIN_URL,
        label="icty",
        response_header="ICTY-Time",
        payload=payload,
        locale=locale,
        extra_headers={"Connection": "close"},
    )
    token = find_auth_token(decoded)
    if not token:
        raise IHourExportError(
            "Sign-in response decoded, but no auth_token was found. "
            "This may mean wrong credentials, additional verification, or a changed API."
        )
    return token, decoded


def sync_payload(last_synced: str, page: int | None, migration_policy: str, unique: bool) -> dict[str, Any]:
    return {
        "commits": None,
        "last_synced": last_synced,
        "migration_policy": migration_policy,
        "page": page,
        "pagination_finish": False,
        "pagination_id": None,
        "per_page": 0,
        "unique": unique,
    }


def _as_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    try:
        return int(float(value))
    except Exception:
        return default


def _get_from(data: Any, *keys: str, default: Any = None) -> Any:
    if not isinstance(data, dict):
        return default
    for key in keys:
        if key in data:
            return data[key]
    return default


def pull_sync_pages(
    session: requests.Session,
    token: str,
    *,
    locale: str,
    last_synced: str,
    migration_policy: str,
    unique: bool,
    max_pages: int,
) -> list[Any]:
    pages: list[Any] = []
    page: int | None = None
    for _page_index in range(max_pages):
        payload = sync_payload(last_synced, page, migration_policy, unique)
        print(f"Pulling sync page {page if page is not None else 1}...", file=sys.stderr)
        decoded, _text, _response = post_wrapped(
            session,
            SYNC_URL,
            label="cloud_sync",
            response_header="CL-SYNC-Time",
            payload=payload,
            auth_token=token,
            locale=locale,
        )
        pages.append(decoded)
        next_page = _as_int(_get_from(decoded, "next_page", "nextPage"), default=0)
        if not next_page:
            break
        if page is not None and next_page == page:
            raise IHourExportError(f"Server repeated next_page={next_page}; refusing infinite loop")
        page = next_page
    else:
        raise IHourExportError(f"Stopped at --max-pages={max_pages}; increase it if needed")
    return pages


def redact_secrets(value: Any) -> Any:
    if isinstance(value, dict):
        redacted = {}
        for key, item in value.items():
            if key.lower() in {"auth_token", "token", "password", "confirm_password"}:
                redacted[key] = "<redacted>"
            else:
                redacted[key] = redact_secrets(item)
        return redacted
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    return value
