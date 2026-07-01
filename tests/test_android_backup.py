import json
import unittest

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from ihour_exporter.android_backup import (
    ANDROID_BACKUP_KEY,
    AndroidBackupError,
    decrypt_android_backup,
)


def _encrypt_android_backup_payload(payload: dict) -> bytes:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    pad_len = (16 - (len(raw) % 16)) % 16
    raw += b"\x00" * pad_len
    cipher = Cipher(algorithms.AES(ANDROID_BACKUP_KEY), modes.ECB())
    encryptor = cipher.encryptor()
    return (encryptor.update(raw) + encryptor.finalize()).hex().upper().encode("ascii")


def test_decrypt_android_backup_accepts_hex_encoded_aes_ecb_json():
    payload = {"mEntries": [{"title": "test", "records": [{"minute": 30}]}]}

    decoded = decrypt_android_backup(_encrypt_android_backup_payload(payload))

    assert decoded == payload


def test_decrypt_android_backup_rejects_binary_ios_style_input():
    with unittest.TestCase().assertRaisesRegex(AndroidBackupError, "Android iHour backup"):
        decrypt_android_backup(b"\x00\xffnot hex backup")

