"""Encryption at rest. The master key lives OUTSIDE the application folder, so a copied, moved or
cloned package cannot read the course vault or the personal data in the database.

Key sources, in order: DFIR_MASTER_KEY (hosting secret), then the key file
(DFIR_KEY_FILE, default ~/.dfir_academy/master.key).
"""
import base64
import os
import uuid
from functools import lru_cache
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESSIV
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


class KeyProblem(Exception):
    pass


def key_file():
    return Path(os.environ.get("DFIR_KEY_FILE", Path.home() / ".dfir_academy" / "master.key"))


def _derive(master, purpose, length=32):
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=None, info=purpose.encode()).derive(master)


def machine_id():
    for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        if Path(p).exists():
            return Path(p).read_text().strip()
    if os.name == "nt":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as k:
            return winreg.QueryValueEx(k, "MachineGuid")[0]
    return f"{uuid.getnode():x}"


def _wrapper():
    return Fernet(base64.urlsafe_b64encode(_derive(machine_id().encode(), "machine-binding")))


def _write_key_file(text):
    f = key_file()
    f.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as h:
        h.write(text)


def master_key_text():
    env = os.environ.get("DFIR_MASTER_KEY")
    if env:
        return env.strip()
    f = key_file()
    if not f.exists():
        _write_key_file("plain:" + Fernet.generate_key().decode())
    mode, _, value = f.read_text().strip().partition(":")
    if mode == "bound":
        try:
            return _wrapper().decrypt(value.encode()).decode()
        except InvalidToken:
            raise KeyProblem("This key file is bound to another computer. Restore with the recovery key.") from None
    return value


def bind_to_machine():
    """Make the key file useless if copied to another computer."""
    _write_key_file("bound:" + _wrapper().encrypt(master_key_text().encode()).decode())


def restore_key(recovery):
    Fernet(recovery.encode())  # validates the format
    _write_key_file("plain:" + recovery)


@lru_cache(maxsize=4)
def _ciphers(text):
    try:
        master = base64.urlsafe_b64decode(text)
        assert len(master) == 32
    except Exception:
        raise KeyProblem("The master key is not valid.") from None
    return Fernet(base64.urlsafe_b64encode(_derive(master, "data"))), AESSIV(_derive(master, "lookup", 64))


def _c():
    return _ciphers(master_key_text())


def seal_bytes(data):
    return b"ENC1" + _c()[0].encrypt(data)


def open_bytes(blob):
    if not blob.startswith(b"ENC1"):
        return blob
    try:
        return _c()[0].decrypt(blob[4:])
    except InvalidToken:
        raise KeyProblem("Wrong master key, or the file was altered.") from None


def enc(text):
    return "enc1:" + _c()[0].encrypt(str(text).encode()).decode() if text else text


def det(text):
    """Deterministic, so that a UNIQUE constraint still works (used for e-mail addresses only)."""
    return "det1:" + base64.urlsafe_b64encode(_c()[1].encrypt(text.encode(), None)).decode()


def dec(value):
    """Decrypt a stored value; anything that is not ours is returned unchanged."""
    try:
        if isinstance(value, str) and value.startswith("enc1:"):
            return _c()[0].decrypt(value[5:].encode()).decode()
        if isinstance(value, str) and value.startswith("det1:"):
            return _c()[1].decrypt(base64.urlsafe_b64decode(value[5:]), None).decode()
        if isinstance(value, bytes) and value.startswith(b"ENC1"):
            return _c()[0].decrypt(value[4:])
    except (InvalidToken, InvalidTag, ValueError):
        pass
    return value
