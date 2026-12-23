"""Accounts, passwords, lockout, roles and audit."""
import base64
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time

from . import crypto, db

ROLES = ("student", "instructor", "admin")
MAX_FAILED, LOCK_SECONDS, IDLE_SECONDS = 5, 15 * 60, 30 * 60
MAX_PENDING = 200
_N, _R, _P = 2**14, 8, 1


class AuthError(Exception):
    pass


def hash_password(password):
    salt = os.urandom(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return f"scrypt${_N}${_R}${_P}${base64.b64encode(salt).decode()}${base64.b64encode(key).decode()}"


def verify_password(password, stored):
    try:
        _, n, r, p, salt, key = stored.split("$")
        new = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(new, base64.b64decode(key))
    except (ValueError, TypeError):
        return False


_DUMMY = hash_password(secrets.token_hex(16))  # equalises timing for unknown users


def password_problem(password, username=""):
    if len(password) < 10 or len(password) > 128:
        return "Password must be 10 to 128 characters."
    if not all(re.search(p, password) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]")):
        return "Use upper and lower case letters, a digit and a symbol."
    if username and username.lower() in password.lower():
        return "Password must not contain your username."
    return None


def audit(user_id, action, detail=""):
    db.run("INSERT INTO audit(at,user_id,action,detail) VALUES(?,?,?,?)", (time.time(), user_id, action, detail[:300]))


def register(username, full_name, email, password, role="student", status="pending"):
    username, full_name, email = username.strip(), " ".join(full_name.split()), email.strip().lower()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
        raise AuthError("Username: 3 to 32 letters, digits, dot, dash or underscore.")
    if not 2 <= len(full_name) <= 80 or re.search(r"[<>]|^[=+\-@]", full_name):
        raise AuthError("Enter your full name (2 to 80 characters).")
    if len(email) > 120 or not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", email):
        raise AuthError("Enter a valid e-mail address.")
    problem = password_problem(password, username)
    if problem:
        raise AuthError(problem)
    if role not in ROLES:
        raise AuthError("Unknown role.")
    try:
        with db.connect() as con:
            if status == "pending" and con.execute("SELECT COUNT(*) FROM users WHERE status='pending'").fetchone()[0] >= MAX_PENDING:
                raise AuthError("Registration is temporarily closed. Contact your administrator.")
            uid = con.execute(
                "INSERT INTO users(username,full_name,email,password_hash,role,status,created) VALUES(?,?,?,?,?,?,?)",
                (username, crypto.enc(full_name), crypto.det(email), hash_password(password), role, status, time.time())).lastrowid
            con.execute("UPDATE users SET user_code=? WHERE id=?", (f"DF-{uid:05d}", uid))
    except sqlite3.IntegrityError:
        raise AuthError("That username or e-mail cannot be registered.") from None
    audit(uid, "register", username)
    return uid


def login(username, password):
    u = db.row("SELECT * FROM users WHERE username=?", (username.strip(),))
    if not u:
        verify_password(password, _DUMMY)
        audit(None, "login_failed", username[:32])
        raise AuthError("Invalid username or password.")
    if u["locked_until"] > time.time():
        raise AuthError("Account temporarily locked. Try again in 15 minutes.")
    if not verify_password(password, u["password_hash"]):
        with db.connect() as con:
            con.execute("UPDATE users SET failed=failed+1 WHERE id=?", (u["id"],))
            con.execute("UPDATE users SET locked_until=?, failed=0 WHERE id=? AND failed>=?",
                        (time.time() + LOCK_SECONDS, u["id"], MAX_FAILED))
        audit(u["id"], "login_failed")
        raise AuthError("Invalid username or password.")
    if u["status"] != "active":
        raise AuthError("Registration is awaiting approval." if u["status"] == "pending" else "Account disabled.")
    db.run("UPDATE users SET failed=0, locked_until=0 WHERE id=?", (u["id"],))
    audit(u["id"], "login")
    return u["id"], u["session_ver"]


def current_user(user_id, session_ver):
    """Re-read on every page run so disabling, role change or password reset applies at once."""
    u = db.row("SELECT * FROM users WHERE id=?", (user_id,))
    if u and u["status"] == "active" and u["session_ver"] == session_ver:
        return u
    return None


def require(actor_id, *roles):
    u = db.row("SELECT role,status FROM users WHERE id=?", (actor_id,))
    if not u or u["status"] != "active" or u["role"] not in roles:
        raise PermissionError("Not allowed for your role.")


def change_password(user_id, old, new):
    u = db.row("SELECT * FROM users WHERE id=?", (user_id,))
    if not verify_password(old, u["password_hash"]):
        raise AuthError("Current password is wrong.")
    problem = password_problem(new, u["username"])
    if problem or old == new:
        raise AuthError(problem or "Choose a different password.")
    db.run("UPDATE users SET password_hash=?, must_change=0, session_ver=session_ver+1 WHERE id=?",
           (hash_password(new), user_id))
    audit(user_id, "password_changed")


def set_account(actor_id, user_id, *, role=None, status=None):
    require(actor_id, "admin")
    if actor_id == user_id:
        raise AuthError("You cannot change your own role or status.")
    if role is not None:
        if role not in ROLES:
            raise AuthError("Unknown role.")
        db.run("UPDATE users SET role=?, session_ver=session_ver+1 WHERE id=?", (role, user_id))
    if status is not None:
        db.run("UPDATE users SET status=?, locked_until=0, session_ver=session_ver+1 WHERE id=?", (status, user_id))
    audit(actor_id, "account_changed", f"user={user_id} role={role} status={status}")


def reset_password(actor_id, user_id):
    require(actor_id, "admin")
    temp = "Tmp!" + secrets.token_urlsafe(9) + "a1A"
    db.run("UPDATE users SET password_hash=?, must_change=1, failed=0, locked_until=0, session_ver=session_ver+1 WHERE id=?",
           (hash_password(temp), user_id))
    audit(actor_id, "password_reset", f"user={user_id}")
    return temp


def erase(actor_id, user_id):
    """Remove a person's data on request; anonymous scores are kept for course statistics."""
    require(actor_id, "admin")
    if actor_id == user_id:
        raise AuthError("You cannot erase your own account.")
    with db.connect() as con:
        ids = "(SELECT id FROM attempts WHERE user_id=?)"
        con.execute(f"UPDATE responses SET answer='' WHERE attempt_id IN {ids}", (user_id,))
        con.execute(f"DELETE FROM uploads WHERE attempt_id IN {ids}", (user_id,))
        con.execute("UPDATE attempts SET feedback=NULL WHERE user_id=?", (user_id,))
        con.execute("UPDATE audit SET detail='' WHERE user_id=?", (user_id,))
        # Request numbers, dates and status stay in history; the person's words and replies to them do not.
        own = "(SELECT id FROM requests WHERE user_id=?)"
        con.execute(f"UPDATE request_messages SET body='' WHERE request_id IN {own}", (user_id,))
        con.execute("UPDATE requests SET subject='', status='closed', unread=0 WHERE user_id=?", (user_id,))
        con.execute("UPDATE users SET username=?, full_name='Erased user', email=?, password_hash='', status='disabled',"
                    " session_ver=session_ver+1 WHERE id=?",
                    (f"erased{user_id}", f"erased{user_id}", user_id))
    audit(actor_id, "personal_data_erased", f"user={user_id}")
