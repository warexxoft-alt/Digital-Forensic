"""DFIR Academy: streamlit run app.py"""
import os
import time

import streamlit as st

from dfir import assessment, crypto, db, guard, security, support, theme
from views import auth, registry, tutorial

st.set_page_config(page_title="DFIR Academy", page_icon="🔎", layout="wide")


@st.cache_resource
def boot():
    db.init()
    # Optional first administrator for hosted deployments (set as environment secrets, then remove).
    name, pw = os.environ.get("DFIR_ADMIN_USER"), os.environ.get("DFIR_ADMIN_PASSWORD")
    if name and pw and not db.row("SELECT 1 x FROM users WHERE role='admin'"):
        security.register(name, "Platform Administrator", f"{name}@localhost.local", pw, role="admin", status="active")


def build_page(spec, user):
    waiting = support.badge(user) if spec.key == "requests" else 0
    title = f"{spec.title} ({waiting})" if waiting else spec.title
    def run():
        security.require(user["id"], *spec.roles)  # access is checked here for every page
        theme.header(spec)
        spec.fn(user)

    return st.Page(run, title=title, icon=spec.icon, url_path=spec.key, default=spec.key == "home")


def signed_in_user():
    s = st.session_state
    if "uid" not in s:
        return None
    if time.time() - s.get("seen", time.time()) > security.IDLE_SECONDS:
        s.clear()
        st.info("Signed out after 30 minutes of inactivity. Saved answers are kept.")
        return None
    user = security.current_user(s["uid"], s["ver"])
    if not user:
        s.clear()
    return user


def main():
    try:
        boot()
    except crypto.KeyProblem as e:
        st.error(str(e))
        st.stop()
    theme.apply()
    s = st.session_state
    user = signed_in_user()
    guard.apply(user)
    if not user:
        st.navigation([st.Page(auth.show, title="Sign in")], position="hidden").run()
        return
    s["seen"] = time.time()
    if user["must_change"]:
        auth.password(user, forced=True)
        return
    assessment.expire(user["id"])
    if "flash" in s:
        st.warning(s.pop("flash"))

    sections, links = {}, {}
    for spec in registry.for_role(user["role"]):
        links[spec.key] = build_page(spec, user)
        sections.setdefault(spec.section, []).append(links[spec.key])
    s["links"] = links
    nav = st.navigation(sections, expanded=True)
    with st.sidebar:
        theme.user_card(user)
        if st.button("Sign out", width="stretch", help="End this session. Saved answers are kept."):
            security.audit(user["id"], "logout")
            s.clear()
            st.rerun()
    tutorial.first_visit(user)
    nav.run()


main()
