"""Who may take data out. Administrators always may; everyone else only if an administrator allows it."""
from . import db, security

SETTINGS = {"student_downloads": "Students may download their own results",
            "instructor_downloads": "Instructors may download gradebooks, results and learner files"}


def enabled(name):
    r = db.row("SELECT value FROM settings WHERE name=?", (name,))
    return bool(r) and r["value"] == "1"


def set_enabled(actor_id, name, on):
    security.require(actor_id, "admin")
    if name not in SETTINGS:
        raise ValueError(name)
    db.run("INSERT INTO settings(name,value) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",
           (name, "1" if on else "0"))
    security.audit(actor_id, "policy_changed", f"{name}={int(on)}")


def can_download(user_id):
    u = db.row("SELECT role,status FROM users WHERE id=?", (user_id,))
    if not u or u["status"] != "active":
        return False
    if u["role"] == "admin":
        return True
    return enabled(f"{u['role']}_downloads")
