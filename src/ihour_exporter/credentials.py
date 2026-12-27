from __future__ import annotations

import argparse
import ctypes
import getpass
import os
import sys
import json
from dataclasses import dataclass
from typing import Protocol

from .errors import IHourExportError

SERVICE_NAME = "unofficial-ihour-exporter:icity"


@dataclass(frozen=True)
class SavedCredentials:
    email: str
    password: str


class CredentialStore(Protocol):
    def read(self) -> SavedCredentials | None:
        ...

    def write(self, credentials: SavedCredentials) -> None:
        ...

    def delete(self) -> bool:
        ...


class CredentialStoreError(IHourExportError):
    """Raised when the local OS credential store cannot be used."""


class MemoryCredentialStore:
    def __init__(self, credentials: SavedCredentials | None = None) -> None:
        self._credentials = credentials

    def read(self) -> SavedCredentials | None:
        return self._credentials

    def write(self, credentials: SavedCredentials) -> None:
        self._credentials = credentials

    def delete(self) -> bool:
        existed = self._credentials is not None
        self._credentials = None
        return existed


class _FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", ctypes.c_ulong),
        ("dwHighDateTime", ctypes.c_ulong),
    ]


class _CREDENTIALW(ctypes.Structure):
    _fields_ = [
        ("Flags", ctypes.c_ulong),
        ("Type", ctypes.c_ulong),
        ("TargetName", ctypes.c_wchar_p),
        ("Comment", ctypes.c_wchar_p),
        ("LastWritten", _FILETIME),
        ("CredentialBlobSize", ctypes.c_ulong),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", ctypes.c_ulong),
        ("AttributeCount", ctypes.c_ulong),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", ctypes.c_wchar_p),
        ("UserName", ctypes.c_wchar_p),
    ]


class WindowsCredentialStore:
    """Store iHour login in Windows Credential Manager using CredRead/CredWrite."""

    CRED_TYPE_GENERIC = 1
    CRED_PERSIST_LOCAL_MACHINE = 2
    ERROR_NOT_FOUND = 1168

    def __init__(self, service_name: str = SERVICE_NAME) -> None:
        if sys.platform != "win32":
            raise CredentialStoreError("Saved credentials are currently supported only on Windows.")
        self.service_name = service_name
        self._advapi32 = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
        self._advapi32.CredWriteW.argtypes = [ctypes.POINTER(_CREDENTIALW), ctypes.c_ulong]
        self._advapi32.CredWriteW.restype = ctypes.c_bool
        self._advapi32.CredReadW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.POINTER(ctypes.POINTER(_CREDENTIALW)),
        ]
        self._advapi32.CredReadW.restype = ctypes.c_bool
        self._advapi32.CredDeleteW.argtypes = [ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong]
        self._advapi32.CredDeleteW.restype = ctypes.c_bool
        self._advapi32.CredFree.argtypes = [ctypes.c_void_p]
        self._advapi32.CredFree.restype = None

    def write(self, credentials: SavedCredentials) -> None:
        blob = credentials.password.encode("utf-16-le")
        blob_buffer = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
        credential = _CREDENTIALW()
        credential.Type = self.CRED_TYPE_GENERIC
        credential.TargetName = self.service_name
        credential.UserName = credentials.email
        credential.CredentialBlob = ctypes.cast(blob_buffer, ctypes.POINTER(ctypes.c_ubyte))
        credential.CredentialBlobSize = len(blob)
        credential.Persist = self.CRED_PERSIST_LOCAL_MACHINE

        if not self._advapi32.CredWriteW(ctypes.byref(credential), 0):
            raise CredentialStoreError(f"Could not save credentials to Windows Credential Manager. WinError={ctypes.get_last_error()}")

    def read(self) -> SavedCredentials | None:
        credential_ptr = ctypes.POINTER(_CREDENTIALW)()
        ok = self._advapi32.CredReadW(
            self.service_name,
            self.CRED_TYPE_GENERIC,
            0,
            ctypes.byref(credential_ptr),
        )
        if not ok:
            error = ctypes.get_last_error()
            if error == self.ERROR_NOT_FOUND:
                return None
            raise CredentialStoreError(f"Could not read Windows Credential Manager. WinError={error}")
        try:
            credential = credential_ptr.contents
            blob = ctypes.string_at(credential.CredentialBlob, credential.CredentialBlobSize)
            return SavedCredentials(
                email=credential.UserName or "",
                password=blob.decode("utf-16-le"),
            )
        finally:
            self._advapi32.CredFree(credential_ptr)

    def delete(self) -> bool:
        ok = self._advapi32.CredDeleteW(self.service_name, self.CRED_TYPE_GENERIC, 0)
        if ok:
            return True
        error = ctypes.get_last_error()
        if error == self.ERROR_NOT_FOUND:
            return False
        raise CredentialStoreError(f"Could not delete Windows Credential Manager entry. WinError={error}")


def default_credential_store() -> CredentialStore:
    if sys.platform == "darwin":
        return MacCredentialStore()
    return WindowsCredentialStore()


class MacCredentialStore:
    """Store credentials in the user's macOS Keychain."""

    def __init__(self) -> None:
        self.security = ctypes.CDLL('/System/Library/Frameworks/Security.framework/Security')
        self.core = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        self.core.CFRelease.argtypes = [ctypes.c_void_p]
        self.security.SecKeychainItemFreeContent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.security.SecKeychainItemDelete.argtypes = [ctypes.c_void_p]
        self.security.SecKeychainItemModifyAttributesAndData.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
        self.security.SecKeychainFindGenericPassword.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p)]
        self.security.SecKeychainAddGenericPassword.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]

    def _find(self):
        service = SERVICE_NAME.encode()
        account = b'login'
        length = ctypes.c_uint32()
        data = ctypes.c_void_p()
        item = ctypes.c_void_p()
        status = self.security.SecKeychainFindGenericPassword(None, len(service), service, len(account), account, ctypes.byref(length), ctypes.byref(data), ctypes.byref(item))
        if status == -25300:
            return None, None
        if status:
            raise CredentialStoreError(f'Nie można odczytać Pęku kluczy (kod {status}).')
        try:
            value = ctypes.string_at(data, length.value)
        finally:
            self.security.SecKeychainItemFreeContent(None, data)
        return item, value

    def read(self) -> SavedCredentials | None:
        item, value = self._find()
        if item is None:
            return None
        try:
            obj = json.loads(value.decode('utf-8'))
            return SavedCredentials(email=obj['email'], password=obj['password'])
        finally:
            self.core.CFRelease(item)

    def write(self, credentials: SavedCredentials) -> None:
        data = json.dumps({'email': credentials.email, 'password': credentials.password}).encode('utf-8')
        item, _ = self._find()
        if item:
            try:
                status = self.security.SecKeychainItemModifyAttributesAndData(item, None, len(data), data)
            finally:
                self.core.CFRelease(item)
        else:
            service = SERVICE_NAME.encode()
            account = b'login'
            status = self.security.SecKeychainAddGenericPassword(None, len(service), service, len(account), account, len(data), data, None)
        if status:
            raise CredentialStoreError(f'Nie można zapisać w Pęku kluczy (kod {status}).')

    def delete(self) -> bool:
        item, _ = self._find()
        if item is None:
            return False
        try:
            status = self.security.SecKeychainItemDelete(item)
        finally:
            self.core.CFRelease(item)
        if status:
            raise CredentialStoreError(f'Nie można usunąć z Pęku kluczy (kod {status}).')
        return True


def resolve_sync_credentials(args: argparse.Namespace, *, store: CredentialStore | None = None) -> tuple[str, str]:
    if getattr(args, "use_saved_auth", False):
        saved = (store or default_credential_store()).read()
        if not saved:
            raise IHourExportError("No saved iHour/iCity login found. Run `ihour-exporter auth save` first.")
        return saved.email, saved.password

    email = getattr(args, "email", None)
    if not email:
        raise IHourExportError("Pass --email, or use --use-saved-auth after running `ihour-exporter auth save`.")

    password = getattr(args, "password", None)
    password_env = getattr(args, "password_env", None)
    if password_env:
        password = os.environ.get(password_env)
        if not password:
            raise IHourExportError(f"Environment variable {password_env!r} is empty or missing")
    if not password:
        password = getpass.getpass("iCity/iHour password (not echoed): ")
    return email, password

