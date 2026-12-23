"""Sealing the course material and building admin-only exports."""
import io
import os
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from . import content, crypto, db

ROOT = content.ROOT


def seal():
    """Encrypt course content and figures, remove the readable copies, encrypt any older rows."""
    data = content.DATA
    plain = data / "content.json"
    if plain.exists():
        (data / "content.vault").write_bytes(crypto.seal_bytes(plain.read_bytes()))
    media = data / "media"
    if media.exists():
        for f in media.rglob("*"):
            if f.is_file():
                out = data / "vault_media" / (str(f.relative_to(media)) + ".enc")
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(crypto.seal_bytes(f.read_bytes()))
        shutil.rmtree(media)
    deck = data / "deck"
    if deck.exists():
        (data / "vault_deck").mkdir(exist_ok=True)
        for f in deck.iterdir():
            (data / "vault_deck" / f"{f.name}.enc").write_bytes(crypto.seal_bytes(f.read_bytes()))
        shutil.rmtree(deck)
    plain.unlink(missing_ok=True)
    content.load.cache_clear()
    db.init()
    encrypt_rows()
    restrict_files()


def encrypt_rows():
    """Upgrade a database created before encryption was added."""
    plan = [("users", "full_name", crypto.enc), ("users", "email", crypto.det), ("attempts", "payload", crypto.enc),
            ("attempts", "feedback", crypto.enc), ("responses", "answer", crypto.enc), ("uploads", "filename", crypto.enc),
            ("uploads", "data", crypto.seal_bytes)]
    with db.connect() as con:
        for table, col, fn in plan:
            for rowid, v in con.execute(f"SELECT rowid,{col} FROM {table}").fetchall():
                prefix = b"ENC1" if isinstance(v, bytes) else ("enc1:", "det1:")
                if v and not v.startswith(prefix):
                    con.execute(f"UPDATE {table} SET {col}=? WHERE rowid=?", (fn(v), rowid))
    con = sqlite3.connect(db.path())
    con.execute("VACUUM")  # drop old plaintext pages
    con.close()


def restrict_files():
    """Owner-only permissions (on Windows use scripts/harden.ps1)."""
    if os.name == "nt":
        return
    for p in [ROOT, *ROOT.rglob("*")]:
        if ".venv" in p.parts or p.is_symlink():
            continue
        try:
            os.chmod(p, 0o700 if p.is_dir() else 0o600)
        except OSError:
            pass


def database_backup():
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "copy.db"
        src, dst = sqlite3.connect(db.path()), sqlite3.connect(dest)
        with dst:
            src.backup(dst)
        src.close(), dst.close()
        return crypto.seal_bytes(dest.read_bytes())


def application_zip():
    """Code plus sealed content. No database, no key, no readable course material."""
    buf = io.BytesIO()
    skip_dirs = {"__pycache__", ".pytest_cache", "media", "deck", ".venv", "backups", ".git"}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in ROOT.rglob("*"):
            rel = f.relative_to(ROOT)
            if not f.is_file() or skip_dirs & set(rel.parts) or ".db" in f.name or f.name in (
                    "content.json", "master.key", "secrets.toml"):
                continue
            z.write(f, Path("dfir_academy") / rel)
    return buf.getvalue()
