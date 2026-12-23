import json
from datetime import datetime

import pandas as pd
import streamlit as st

from dfir import assessment, content, db, package, policy, reports, security, theme


def marking(user):
    security.require(user["id"], "instructor", "admin")
    queue = db.rows("SELECT a.*,u.user_code,u.full_name FROM attempts a JOIN users u ON u.id=a.user_id "
                    "WHERE a.status='awaiting' AND a.user_id<>? ORDER BY a.submitted_at", (user["id"],))
    if not queue:
        st.success("Nothing is waiting to be marked.")
        return
    by_id = {a["id"]: a for a in queue}
    aid = st.selectbox(f"{len(queue)} waiting", list(by_id), format_func=lambda i:
                       f"{by_id[i]['user_code']} · {by_id[i]['full_name']} · {by_id[i]['title']}")
    a = by_id[aid]
    theme.pills(f"out of {a['max_score']:g}", "LATE" if a["late"] else "on time",
                f"{(a['submitted_at'] - a['started_at']) / 60:.0f} min taken")
    given = assessment.answers(aid)
    for q in json.loads(a["payload"]):
        with st.container(border=True):
            st.markdown(f"**Task {q['no']}.** {q['text']}")
            st.text(given.get(q["no"]) or "(no answer)")
    f = db.row("SELECT * FROM uploads WHERE attempt_id=?", (aid,))
    if f:
        st.caption(f"Attachment {f['filename']} · SHA-256 {f['sha256']}. Treat learner files as untrusted.")
        name, data = f["filename"].lower(), bytes(f["data"])
        if name.endswith(".png"):
            st.image(data)
        elif name.endswith(".txt"):
            st.text(data.decode(errors="replace")[:20000])
        if policy.can_download(user["id"]):
            st.download_button(f"⬇ {f['filename']}", data, f["filename"], "application/octet-stream",
                               on_click=security.audit, args=(user["id"], "file_download", f"attempt={aid}"))
        elif not name.endswith((".png", ".txt")):
            st.info("Ask an administrator to allow instructor downloads to open this file.")
    with st.form(f"mark{aid}"):
        score = st.number_input("Score", 0.0, float(a["max_score"]), step=0.5, help="Marks awarded out of the total")
        feedback = st.text_area("Feedback", max_chars=4000, help="The learner sees this with the mark")
        if st.form_submit_button("Save mark", type="primary"):
            assessment.mark(user["id"], aid, score, feedback)
            st.rerun()


def gradebook(user):
    security.require(user["id"], "instructor", "admin")
    df = reports.results()
    if df.empty:
        st.info("No attempts recorded yet.")
        return
    who = st.multiselect("Filter learners", sorted(df["User ID"].unique()), help="Leave empty for everyone")
    view = df[df["User ID"].isin(who)] if who else df
    best = reports.best_marked(view)
    if len(best):
        s = best.groupby(["User ID", "Name"], as_index=False).agg(Items=("Item", "count"), Marks=("Score", "sum"),
                                                                  Average=("Percent", "mean"))
        theme.table(user, s.round(1))
    theme.table(user, view)
    if policy.can_download(user["id"]):
        for col, (fmt, label) in zip(st.columns(3), [("pdf", "⬇ PDF"), ("xlsx", "⬇ Excel"), ("csv", "⬇ CSV")]):
            col.download_button(label, lambda fmt=fmt: reports.export(user["id"], view, fmt, "DFIR cohort gradebook"),
                                f"gradebook.{fmt}", width="stretch")
    else:
        st.caption("Exports are restricted to administrators.")

    st.subheader("Most-missed auto-marked questions")
    miss = db.rows("SELECT a.title AS Item, r.question_no AS Question, COUNT(*) AS Answered,"
                   " ROUND(100.0*SUM(r.correct=0)/COUNT(*),1) AS 'Wrong %' FROM responses r"
                   " JOIN attempts a ON a.id=r.attempt_id WHERE a.item_type IN ('quiz','check')"
                   " AND r.correct IS NOT NULL GROUP BY a.item_type,a.item_id,r.question_no"
                   " ORDER BY 4 DESC, 3 DESC LIMIT 15")
    theme.table(user, pd.DataFrame(miss))

    with st.expander("Allow a retake (deletes the chosen attempt; recorded in the audit log)"):
        rows = db.rows("SELECT a.id,u.user_code,a.title,a.status FROM attempts a JOIN users u ON u.id=a.user_id"
                       " WHERE a.user_id<>? ORDER BY a.started_at DESC", (user["id"],))
        opts = {r["id"]: f"{r['user_code']} · {r['title']} · {r['status']} · #{r['id']}" for r in rows}
        if opts:
            aid = st.selectbox("Attempt", list(opts), format_func=opts.get)
            if st.checkbox("Confirm", key=f"void{aid}") and st.button("Void attempt"):
                assessment.reopen(user["id"], aid)
                st.rerun()


def admin(user):
    security.require(user["id"], "admin")
    users = db.rows("SELECT id,user_code,username,full_name,email,role,status FROM users ORDER BY id")
    pending_tab, manage, create, protection, log = st.tabs(
        ["Pending approvals", "Accounts", "Add account", "Protection and exports", "Audit log"])
    with pending_tab:
        pending = [u for u in users if u["status"] == "pending"]
        if not pending:
            st.success("No pending registrations.")
        for u in pending:
            with st.container(border=True):
                info, yes, no = st.columns([4, 1, 1])
                info.text(f"{u['user_code']}  {u['full_name']}\n{u['username']}  {u['email']}")
                if yes.button("Approve", key=f"ok{u['id']}", type="primary"):
                    security.set_account(user["id"], u["id"], status="active")
                    st.rerun()
                if no.button("Reject", key=f"no{u['id']}"):
                    security.set_account(user["id"], u["id"], status="disabled")
                    st.rerun()
    with manage:
        st.dataframe(pd.DataFrame(users).drop(columns="id"), hide_index=True, width="stretch")
        others = {u["id"]: u for u in users if u["id"] != user["id"]}
        if others:
            uid = st.selectbox("Account", list(others),
                               format_func=lambda i: f"{others[i]['user_code']} · {others[i]['username']}")
            u = others[uid]
            role = st.selectbox("Role", security.ROLES, security.ROLES.index(u["role"]), key=f"role{uid}",
                                help="Admins have full access, including the training deck")
            status = st.selectbox("Status", ["pending", "active", "disabled"],
                                  ["pending", "active", "disabled"].index(u["status"]), key=f"status{uid}")
            a, b = st.columns(2)
            if a.button("Save changes", type="primary"):
                security.set_account(user["id"], uid, role=role, status=status)
                st.rerun()
            if b.button("Reset password", help="Creates a one-time temporary password"):
                st.warning("Give this temporary password to the user privately. It is shown once.")
                st.code(security.reset_password(user["id"], uid), language=None)
            with st.expander("Erase this person's data (irreversible)"):
                st.caption("Removes name, e-mail, answers, files and feedback. Anonymous scores remain.")
                if st.checkbox("I confirm the erasure", key=f"erase{uid}") and st.button("Erase personal data"):
                    security.erase(user["id"], uid)
                    st.rerun()
    with create:
        with st.form("create", clear_on_submit=True):
            name, email, username = st.text_input("Full name"), st.text_input("E-mail"), st.text_input("Username")
            role = st.selectbox("Role", security.ROLES)
            pw = st.text_input("Temporary password", type="password")
            if st.form_submit_button("Create"):
                try:
                    uid = security.register(username, name, email, pw, role=role, status="active")
                    db.run("UPDATE users SET must_change=1 WHERE id=?", (uid,))
                    security.audit(user["id"], "account_created", f"user={uid} role={role}")
                    st.success("Account created. The user must change the password at first sign-in.")
                except security.AuthError as e:
                    st.error(str(e))
    with protection:
        _protection(user)
    with log:
        entries = db.rows("SELECT a.at,u.user_code,a.action,a.detail FROM audit a LEFT JOIN users u ON u.id=a.user_id"
                          " ORDER BY a.id DESC LIMIT 500")
        for e in entries:
            e["at"] = datetime.fromtimestamp(e["at"]).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
        st.dataframe(pd.DataFrame(entries), hide_index=True, width="stretch")


def _protection(user):
    st.subheader("Download policy")
    st.caption("Administrators can always export. Everyone else is blocked unless switched on here.")
    for name, label in policy.SETTINGS.items():
        now = policy.enabled(name)
        new = st.toggle(label, now, key=f"policy_{name}")
        if new != now:
            policy.set_enabled(user["id"], name, new)
            st.rerun()
    st.subheader("Administrator exports")
    with st.form("confirm", clear_on_submit=True):
        what = st.selectbox("Export", ["Encrypted database backup", "Application package (sealed content, no key)",
                                       "Readable course content (JSON)"])
        pw = st.text_input("Re-enter your password", type="password")
        go = st.form_submit_button("Prepare", help="Checks your password, then offers the download")
    if not go:
        return
    stored = db.row("SELECT password_hash FROM users WHERE id=?", (user["id"],))["password_hash"]
    if not security.verify_password(pw, stored):
        security.audit(user["id"], "export_refused", what)
        st.error("Password is wrong.")
        return
    security.require(user["id"], "admin")
    if what.startswith("Encrypted"):
        data, name = package.database_backup(), "dfir_backup.db.enc"
    elif what.startswith("Application"):
        data, name = package.application_zip(), "dfir_academy_package.zip"
    else:
        data, name = json.dumps(content.load(), ensure_ascii=False).encode(), "course_content.json"
    security.audit(user["id"], "admin_export", what)
    st.download_button(f"⬇ {name}", data, name, "application/octet-stream", on_click="ignore")
