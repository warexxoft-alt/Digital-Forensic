"""Training deck library. Every read is checked: administrators only."""
import json
import re

from . import content, crypto, security


def _read(actor_id, name):
    security.require(actor_id, "admin")
    sealed = content.DATA / "vault_deck" / f"{name}.enc"
    if sealed.exists():
        return crypto.open_bytes(sealed.read_bytes())
    plain = content.DATA / "deck" / name
    return plain.read_bytes() if plain.exists() else None


def index(actor_id):
    raw = _read(actor_id, "index.json")
    return json.loads(raw) if raw else None


def slide_image(actor_id, number):
    return _read(actor_id, f"{int(number):03d}.png")


def original(actor_id):
    return _read(actor_id, "original.pptx")


def search(deck, query):
    q = query.strip()
    if not q:
        return []
    start = re.compile(r"(?<!\w)" + re.escape(q), re.IGNORECASE)  # match from the start of a word
    return [s["no"] for s in deck["slides"] if start.search(" ".join([s["title"], *s["text"], s["notes"]]))]
