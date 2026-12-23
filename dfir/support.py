"""Requests and questions. History is kept: nothing here deletes a request.

Everyone except administrators raises requests and sees only their own; administrators see and answer all.
Subjects and messages are encrypted at rest.
"""
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from . import crypto, db, security

CATEGORIES = ("Question about course content", "Exercise, lab or marking", "Account or access",
              "Technical problem", "Download or copy permission", "Other")
STATUSES = ("pending", "answered", "closed")
MAX_PENDING, MAX_SUBJECT, MAX_BODY = 10, 120, 4000


class RequestError(Exception):
    pass


def zone():
    return ZoneInfo(os.environ.get("DFIR_TZ", "Africa/Lagos"))


def when(ts):
    return datetime.fromtimestamp(ts, zone()).strftime("%Y-%m-%d %H:%M")


def number(request_id):
    return f"REQ-{request_id:06d}"


def _user(user_id):
    u = db.row("SELECT id,role,status FROM users WHERE id=?", (user_id,))
    if not u or u["status"] != "active":
        raise PermissionError("Sign in with an active account.")
    return u


def _text(value, limit, label):
    value = str(value or "").strip()
    if not value:
        raise RequestError(f"Enter {label}.")
    if len(value) > limit:
        raise RequestError(f"{label.capitalize()} is limited to {limit} characters.")
    return value


def create(user_id, category, subject, body):
    if _user(user_id)["role"] == "admin":
        raise RequestError("Administrators answer requests; they do not raise them.")
    if category not in CATEGORIES:
        raise RequestError("Choose a category.")
    subject, body = _text(subject, MAX_SUBJECT, "a subject"), _text(body, MAX_BODY, "your question")
    now = time.time()
    with db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        n = con.execute("SELECT COUNT(*) FROM requests WHERE user_id=? AND status='pending'", (user_id,)).fetchone()[0]
        if n >= MAX_PENDING:
            raise RequestError(f"You already have {MAX_PENDING} pending requests. Wait for a reply.")
        rid = con.execute("INSERT INTO requests(user_id,category,subject,created,updated) VALUES(?,?,?,?,?)",
                          (user_id, category, crypto.enc(subject), now, now)).lastrowid
        con.execute("INSERT INTO request_messages(request_id,author_id,body,created) VALUES(?,?,?,?)",
                    (rid, user_id, crypto.enc(body), now))
    security.audit(user_id, "request_created", number(rid))
    return rid


def get(actor_id, request_id):
    u = _user(actor_id)
    r = db.row("SELECT r.*,u.user_code,u.username,u.full_name FROM requests r JOIN users u ON u.id=r.user_id "
               "WHERE r.id=?", (request_id,))
    if not r or (u["role"] != "admin" and r["user_id"] != actor_id):
        raise PermissionError("Request not found.")  # same answer either way, so numbers reveal nothing
    return r


def messages(actor_id, request_id):
    get(actor_id, request_id)
    return db.rows("SELECT m.*,u.full_name,u.role FROM request_messages m JOIN users u ON u.id=m.author_id "
                   "WHERE m.request_id=? ORDER BY m.id", (request_id,))


def reply(actor_id, request_id, body, close=False):
    """An administrator reply answers the request; a follow-up from the owner makes it pending again."""
    u, r = _user(actor_id), get(actor_id, request_id)
    body = _text(body, MAX_BODY, "a reply")
    admin = u["role"] == "admin"
    status = "closed" if close else "answered" if admin else "pending"
    now = time.time()
    with db.connect() as con:
        con.execute("INSERT INTO request_messages(request_id,author_id,body,created) VALUES(?,?,?,?)",
                    (request_id, actor_id, crypto.enc(body), now))
        con.execute("UPDATE requests SET status=?, updated=?, unread=? WHERE id=?",
                    (status, now, int(admin and r["user_id"] != actor_id), request_id))
    security.audit(actor_id, "request_reply", f"{number(request_id)} {status}")


def close(actor_id, request_id):
    get(actor_id, request_id)
    db.run("UPDATE requests SET status='closed', updated=? WHERE id=?", (time.time(), request_id))
    security.audit(actor_id, "request_closed", number(request_id))


def mark_read(actor_id, request_id):
    db.run("UPDATE requests SET unread=0 WHERE id=? AND user_id=?", (request_id, actor_id))


def search(actor_id, *, user_code="", username="", request_no="", date_from=None, date_to=None, status=None, text=""):
    """Newest first. Non-administrators are always limited to their own requests."""
    u = _user(actor_id)
    sql = "SELECT r.*,u.user_code,u.username,u.full_name FROM requests r JOIN users u ON u.id=r.user_id WHERE 1=1"
    args = []
    if u["role"] != "admin":
        sql, args = sql + " AND r.user_id=?", [actor_id]
    for column, value in (("u.user_code", user_code), ("u.username", username)):
        if value.strip():
            sql += f" AND instr(lower({column}), ?)>0"
            args.append(value.strip().lower())
    if request_no.strip():
        digits = request_no.strip().upper().removeprefix("REQ-")
        if not digits.isdigit() or len(digits) > 12:
            return []
        sql += " AND r.id=?"
        args.append(int(digits))
    if status:
        if status not in STATUSES:
            raise RequestError("Unknown status.")
        sql += " AND r.status=?"
        args.append(status)
    start_of = lambda d: datetime(d.year, d.month, d.day, tzinfo=zone()).timestamp()
    if date_from:
        sql += " AND r.created>=?"
        args.append(start_of(date_from))
    if date_to:
        sql += " AND r.created<?"
        args.append(start_of(date_to) + 86400)
    found = db.rows(sql + " ORDER BY r.updated DESC, r.id DESC", args)
    if text.strip():  # encrypted columns cannot be searched in SQL
        q = text.strip().lower()
        bodies = {}
        for m in db.rows("SELECT request_id,body FROM request_messages"):
            bodies.setdefault(m["request_id"], []).append(m["body"].lower())
        found = [r for r in found if q in r["subject"].lower() or any(q in b for b in bodies.get(r["id"], []))]
    return found


def counts(actor_id):
    out = dict.fromkeys(STATUSES, 0)
    for r in search(actor_id):
        out[r["status"]] += 1
    return out


def badge(user):
    """Number for the menu: waiting requests for admins, unread replies for everyone else."""
    if user["role"] == "admin":
        return db.row("SELECT COUNT(*) n FROM requests WHERE status='pending'")["n"]
    return db.row("SELECT COUNT(*) n FROM requests WHERE user_id=? AND unread=1", (user["id"],))["n"]
