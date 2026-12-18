"""Protect per-account auto-login credentials at rest (Windows DPAPI envelope).

``data/accounts/<id>/auto-login.json`` holds the optional email/password/TOTP used by the
gateway's own re-login. It is never in the database, logs or API responses, and the file
is owner-only (0600 / Windows ACL). On Windows the JSON payload is additionally sealed
with DPAPI in the current-user scope before it touches disk::

    {"v": 1, "dpapi": "<base64>"}

Without the same Windows user profile the file cannot be decrypted (a copied backup from
another machine/user or a stolen data directory is unreadable). Non-Windows hosts have no
DPAPI; there the payload stays plaintext JSON with the same owner-only permissions (an
explicit host limitation, documented in docs/OPERATIONS_FA.md). Legacy plaintext files are
read transparently and migrated on the next read in ``accounts.read_auto_login``.

Only stdlib; values are never logged here. Tests can monkeypatch ``protect_bytes`` /
``unprotect_bytes`` to exercise the envelope deterministically on every platform.
"""

import base64
import json
import os
from pathlib import Path

ENVELOPE_VERSION = 1
_DPAPI_UI_FORBIDDEN = 0x01


def _dpapi(data: bytes, protect: bool) -> bytes | None:
    """CryptProtectData / CryptUnprotectData (current-user scope); None when unavailable."""
    if os.name != "nt" or not isinstance(data, (bytes, bytearray)):
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [
                ("cbData", wintypes.DWORD),
                ("pbData", ctypes.POINTER(ctypes.c_char)),
            ]

        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        crypt32.CryptProtectData.restype = wintypes.BOOL
        crypt32.CryptUnprotectData.restype = wintypes.BOOL
        buffer = ctypes.create_string_buffer(bytes(data), len(data))
        blob_in = DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
        blob_out = DATA_BLOB()
        call = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
        ok = call(
            ctypes.byref(blob_in),
            None,
            None,
            None,
            None,
            _DPAPI_UI_FORBIDDEN,
            ctypes.byref(blob_out),
        )
        if not ok:
            return None
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            if blob_out.pbData:
                kernel32.LocalFree(blob_out.pbData)
    except Exception:  # noqa: BLE001 - never break credential handling on DPAPI quirks
        return None


def protect_bytes(data: bytes) -> bytes | None:
    return _dpapi(data, True)


def unprotect_bytes(data: bytes) -> bytes | None:
    return _dpapi(data, False)


def is_protected(data) -> bool:
    return isinstance(data, dict) and "dpapi" in data


def encode_credentials(payload: dict) -> dict:
    """Seal the payload into the on-disk envelope when protection is available.

    Falls back to the caller's plaintext dict on hosts without DPAPI (or if sealing fails);
    the caller still enforces owner-only permissions. Never raises.
    """
    plain = dict(payload or {})
    raw = json.dumps(plain, ensure_ascii=False, sort_keys=True).encode("utf-8")
    sealed = protect_bytes(raw)
    if not sealed:
        return plain
    return {"v": ENVELOPE_VERSION, "dpapi": base64.b64encode(sealed).decode("ascii")}


def decode_credentials(data) -> dict | None:
    """Return the credential dict from a legacy plaintext or DPAPI envelope object."""
    if not isinstance(data, dict):
        return None
    if "dpapi" not in data:
        return data
    if data.get("v") != ENVELOPE_VERSION:
        return None
    try:
        sealed = base64.b64decode(str(data.get("dpapi") or ""), validate=True)
    except (ValueError, TypeError):
        return None
    if not sealed:
        return None
    raw = unprotect_bytes(sealed)
    if not raw:
        return None
    try:
        inner = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    return inner if isinstance(inner, dict) else None


def read_credential_file(path) -> dict | None:
    """Read a credentials file (plaintext or sealed); None when missing/unreadable."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    creds = decode_credentials(data)
    if not isinstance(creds, dict) or not creds.get("email") or not creds.get("password"):
        return None
    return creds
