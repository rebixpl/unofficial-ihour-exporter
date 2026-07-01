from __future__ import annotations

import hashlib
import json
import re
import zlib
from typing import Any

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
except Exception as exc:  # pragma: no cover - dependency import guard
    raise SystemExit(
        "Missing Python package 'cryptography'. Install it with:\n"
        "  python -m pip install cryptography\n"
        f"Original error: {exc!r}"
    )

from .errors import IHourExportError


def compact_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def pkcs7_pad(data: bytes, block_size: int = 16) -> bytes:
    pad_len = block_size - (len(data) % block_size)
    return data + bytes([pad_len]) * pad_len


def pkcs7_unpad(data: bytes, block_size: int = 16) -> bytes:
    if not data:
        raise ValueError("empty padded payload")
    pad_len = data[-1]
    if pad_len < 1 or pad_len > block_size:
        raise ValueError(f"invalid PKCS7 padding length {pad_len}")
    if data[-pad_len:] != bytes([pad_len]) * pad_len:
        raise ValueError("invalid PKCS7 padding bytes")
    return data[:-pad_len]


def magic_key(label: str, salt: str) -> bytes:
    left = hashlib.sha256(label.encode("utf-8")).digest()
    right = hashlib.sha256(salt.encode("utf-8")).digest()
    return left[:16] + right[16:32]


def aes_cbc_encrypt(key: bytes, data: bytes) -> bytes:
    cipher = Cipher(algorithms.AES(key), modes.CBC(bytes(16)))
    encryptor = cipher.encryptor()
    return encryptor.update(pkcs7_pad(data)) + encryptor.finalize()


def aes_cbc_decrypt(key: bytes, data: bytes) -> bytes:
    cipher = Cipher(algorithms.AES(key), modes.CBC(bytes(16)))
    decryptor = cipher.decryptor()
    return pkcs7_unpad(decryptor.update(data) + decryptor.finalize())


def api_salt(api_time: int) -> str:
    return str(api_time // 1441)


def encode_request(label: str, payload: Any, post_at: int) -> bytes:
    raw = compact_json(payload).encode("utf-8")
    compressed = zlib.compress(raw)
    return aes_cbc_encrypt(magic_key(label, str(post_at)), compressed)


def parse_int_header(value: str | None, header_name: str) -> int:
    if not value:
        raise IHourExportError(f"Missing encrypted response header {header_name!r}")
    match = re.search(r"-?\d+", value)
    if not match:
        raise IHourExportError(f"Header {header_name!r} is not numeric: {value!r}")
    return int(match.group(0))


def decode_encrypted_response(label: str, body: bytes, time_header_value: str | None, time_header_name: str) -> str:
    api_time = parse_int_header(time_header_value, time_header_name)
    compressed = aes_cbc_decrypt(magic_key(label, api_salt(api_time)), body)
    return zlib.decompress(compressed).decode("utf-8")


def decode_json_response(response: Any, label: str, time_header_name: str) -> tuple[Any, str]:
    body = response.content or b""
    raw_errors: list[str] = []

    if body:
        try:
            raw_text = body.decode("utf-8-sig")
            if raw_text.lstrip().startswith(("{", "[")):
                return json.loads(raw_text), raw_text
            if response.status_code >= 400:
                return {"_non_json_response": raw_text}, raw_text
        except Exception as exc:
            raw_errors.append(f"raw-json: {exc!r}")

    header_value = response.headers.get(time_header_name)
    try:
        text = decode_encrypted_response(label, body, header_value, time_header_name)
        if text.lstrip().startswith(("{", "[")):
            return json.loads(text), text
        if response.status_code >= 400:
            return {"_non_json_response": text}, text
        raise ValueError(f"decrypted response is not JSON: {text[:120]!r}")
    except Exception as exc:
        raw_errors.append(f"encrypted-{label}: {exc!r}")

    header_preview = {
        key: value
        for key, value in response.headers.items()
        if key.lower().startswith(("ic", "cl", "content"))
    }
    raise IHourExportError(
        "Could not decode server response.\n"
        f"HTTP status: {response.status_code}\n"
        f"Headers: {header_preview}\n"
        f"Body prefix hex: {body[:32].hex()}\n"
        f"Tried: {'; '.join(raw_errors)}"
    )
