import json
from functools import lru_cache
from pathlib import Path

from . import crypto

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@lru_cache(maxsize=1)
def load():
    vault = DATA / "content.vault"
    if vault.exists():
        return json.loads(crypto.open_bytes(vault.read_bytes()).decode("utf-8"))
    return json.loads((DATA / "content.json").read_text(encoding="utf-8"))


def figure(src):
    """Bytes of a course figure, sealed or not; None if missing or outside the media folders."""
    plain = (DATA / src).resolve()
    if plain.is_relative_to((DATA / "media").resolve()) and plain.exists():
        return plain.read_bytes()
    if not src.startswith("media/"):
        return None
    sealed = (DATA / "vault_media" / (src[6:] + ".enc")).resolve()
    if sealed.is_relative_to((DATA / "vault_media").resolve()) and sealed.exists():
        return crypto.open_bytes(sealed.read_bytes())
    return None


def find(kind, item_id):
    return next(x for x in load()[kind] if x["id"] == item_id)
