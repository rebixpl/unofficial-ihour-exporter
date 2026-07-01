import json
import zlib

from ihour_exporter.crypto import (
    aes_cbc_decrypt,
    aes_cbc_encrypt,
    api_salt,
    compact_json,
    decode_encrypted_response,
    encode_request,
    magic_key,
)


def test_encode_request_roundtrips_cloud_sync_payload():
    payload = {"hello": "world", "n": 123, "unicode": "ok"}
    post_at = 1_770_000_000

    encoded = encode_request("cloud_sync", payload, post_at)
    decrypted = aes_cbc_decrypt(magic_key("cloud_sync", str(post_at)), encoded)
    decoded = json.loads(zlib.decompress(decrypted).decode("utf-8"))

    assert decoded == payload


def test_decode_encrypted_response_uses_floor_divided_api_time_salt():
    payload = {"commits": [], "next_page": None}
    api_time = 1_770_000_123
    encrypted = aes_cbc_encrypt(
        magic_key("cloud_sync", api_salt(api_time)),
        zlib.compress(compact_json(payload).encode("utf-8")),
    )

    decoded = decode_encrypted_response("cloud_sync", encrypted, str(api_time), "CL-SYNC-Time")

    assert json.loads(decoded) == payload
