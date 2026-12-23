import html
import re

import pandas as pd
import streamlit as st

from dfir import reports, security, support

ICONS = {"pending": "🟡", "answered": "🟢", "closed": "⚪"}


def md(text):
    """User text shown inside Markdown labels must not become links, images or formatting."""
    return re.sub(r"([\\`*_{}\[\]()<>#+\-.!|~:$])", r"\\\1", " ".join(str(text).split()))


def label(r, admin):
    who = f" · {r['user_code']} {r['username']}" if admin else ""
    new = " · 🔔 new reply" if r["unread"] and not admin else ""
    return f"{ICONS[r['status']]} {support.number(r['id'])} · {r['subject']}{who} · {support.when(r['created'])}{new}"


def _bubble(m):
    staff = m["role"] == "admin"
    st.html(f'<div class="msg{" reply" if staff else ""}"><small>{"🛡️ Administrator" if staff else "👤"} '
            f'{html.escape(m["full_name"])} · {support.when(m["created"])}</small>'
            f'<div>{html.escape(m["body"])}</div></div>')


def thread(user, request_id):
    r = support.get(user["id"], request_id)
    admin = user["role"] == "admin"
    with st.container(border=True):
        st.markdown(f"**{support.number(r['id'])}** · {ICONS[r['status']]} {r['status'].title()}")
        st.text(r["subject"])
        st.caption(f"{r['category']} · raised {support.when(r['created'])}"
                   + (f" by {md(r['full_name'])} ({r['user_code']}, {md(r['username'])})" if admin else ""))
        for m in support.messages(user["id"], request_id):
            _bubble(m)
        support.mark_read(user["id"], request_id)
        with st.form(f"reply{request_id}", clear_on_submit=True):
            body = st.text_area("Your response" if admin else "Add a follow-up", max_chars=support.MAX_BODY,
                                help="Kept permanently in the request history")
            shut = st.checkbox("Close the request after sending", help="A later follow-up reopens it")
            if st.form_submit_button("Send", type="primary", help="Post this message"):
                try:
                    support.reply(user["id"], request_id, body, close=shut)
                    st.rerun()
                except support.RequestError as e:
                    st.error(str(e))
        if r["status"] != "closed" and st.button("Close without replying", key=f"close{request_id}",
                                                 help="Marks the request as finished"):
            support.close(user["id"], request_id)
            st.rerun()


def listing(user, rows, key):
    """Status tabs, a selector and the chosen conversation."""
    admin = user["role"] == "admin"
    groups = {"All": rows, **{s.title(): [r for r in rows if r["status"] == s] for s in support.STATUSES}}
    view = st.radio("Show", list(groups), horizontal=True, key=f"{key}_view",
                    format_func=lambda g: f"{g} ({len(groups[g])})", help="Filter by status")
    chosen = {r["id"]: r for r in groups[view]}
    if not chosen:
        st.info("No requests here.")
        return
    wanted = st.session_state.pop("open_request", None)
    if wanted in chosen:
        st.session_state[f"{key}_pick"] = wanted
    if st.session_state.get(f"{key}_pick") not in chosen:
        st.session_state.pop(f"{key}_pick", None)
    pick = st.selectbox("Request", list(chosen), key=f"{key}_pick", format_func=lambda i: label(chosen[i], admin),
                        help="Newest activity first")
    thread(user, pick)


def _inbox(user):
    security.require(user["id"], "admin")
    with st.expander("🔍 Search requests", expanded=True):
        a, b, c = st.columns(3)
        code = a.text_input("User ID", placeholder="DF-00002", help="Full or partial user ID")
        name = b.text_input("Username", help="Full or partial username")
        num = c.text_input("Request number", placeholder="REQ-000001", help="REQ-000001 or just 1")
        d, e = st.columns([1, 2])
        dates = d.date_input("Date raised", value=(), format="YYYY-MM-DD", help="One day, or a start and end date")
        words = e.text_input("Words in the question or reply", help="Searches subjects and messages")
    dates = list(dates) if isinstance(dates, (list, tuple)) else [dates]
    found = support.search(user["id"], user_code=code, username=name, request_no=num, text=words,
                           date_from=dates[0] if dates else None, date_to=dates[-1] if dates else None)
    st.caption(f"{len(found)} request(s) match")
    listing(user, found, "inbox")
    if found:
        table = pd.DataFrame([[support.number(r["id"]), r["user_code"], r["username"], r["category"], r["subject"],
                               r["status"], support.when(r["created"]), support.when(r["updated"])] for r in found],
                             columns=["Request", "User ID", "Username", "Category", "Subject", "Status", "Raised", "Updated"])
        st.download_button("⬇ Export these results (CSV)", lambda: reports.to_csv(table), "requests.csv",
                           on_click=security.audit, args=(user["id"], "request_export", f"rows={len(table)}"),
                           help="Administrators only")


def show(user):
    if user["role"] == "admin":
        _inbox(user)
        return
    new, mine = st.tabs(["➕ New request", "🗂️ My requests and history"])
    with new, st.form("new_request", clear_on_submit=True):
        category = st.selectbox("Category", support.CATEGORIES, help="Helps the administrator route your request")
        subject = st.text_input("Subject", max_chars=support.MAX_SUBJECT, help="A short summary")
        body = st.text_area("Question or request", max_chars=support.MAX_BODY, height=160,
                            help="Do not include passwords")
        if st.form_submit_button("Submit request", type="primary", help="Sends it to the administrator"):
            try:
                st.success(f"Submitted as {support.number(support.create(user['id'], category, subject, body))}.")
            except support.RequestError as e:
                st.error(str(e))
    with mine:
        listing(user, support.search(user["id"]), "mine")


def summary(user):
    """Dashboard panel: status counts and the latest requests."""
    admin = user["role"] == "admin"
    rows = support.search(user["id"])
    st.subheader("Requests from users" if admin else "My requests")
    for col, status in zip(st.columns(3), support.STATUSES):
        col.metric(f"{ICONS[status]} {status.title()}", sum(r["status"] == status for r in rows),
                   help={"pending": "Waiting for an administrator", "answered": "An administrator has replied",
                         "closed": "Finished; kept in history"}[status])
    links = st.session_state.get("links", {})
    # pending first for administrators, newest activity first for everyone
    recent = sorted(rows, key=lambda r: r["status"] != "pending")[:5] if admin else rows[:5]
    for r in recent:
        with st.expander(md(label(r, admin))):
            thread_messages = support.messages(user["id"], r["id"])
            _bubble(thread_messages[0])
            if len(thread_messages) > 1:
                st.caption("Latest message")
                _bubble(thread_messages[-1])
            if "requests" in links and st.button("Open and respond", key=f"dash{r['id']}", help="Full conversation"):
                st.session_state["open_request"] = r["id"]
                st.switch_page(links["requests"])
    if not rows:
        st.caption("No requests yet.")
    if "requests" in links and st.button("✉️ Open the request inbox" if admin else "✉️ Ask a question or make a request",
                                         key="to_requests", help="Requests and responses"):
        st.switch_page(links["requests"])
