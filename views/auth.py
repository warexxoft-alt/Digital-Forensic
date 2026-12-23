import streamlit as st

from dfir import security, theme


def show():
    theme.hero("DFIR Academy", "Digital forensics and incident response: learn, practise, be assessed.")
    left, mid = st.columns([2, 3], gap="large")
    with left:
        theme.feature("📚", "Learn", "Nineteen chapters of notes and an evidence toolbox.")
        theme.feature("🧪", "Practise", "Quizzes, real-life exercises, case labs and skill drills.")
        theme.feature("⏱️", "Be assessed", "Timed work, marks, feedback and progress reports.")
        theme.feature("🛡️", "Protected", "Approved accounts, roles and encrypted personal data.")
    with mid:
        sign_in, register = st.tabs(["Sign in", "Pre-register"])
        with sign_in, st.form("login"):
            user = st.text_input("Username", max_chars=32, help="The name you registered with")
            pw = st.text_input("Password", type="password", max_chars=128,
                               help="Five wrong tries lock the account for 15 minutes")
            if st.form_submit_button("Sign in", type="primary", width="stretch"):
                try:
                    uid, ver = security.login(user, pw)
                    st.session_state.clear()
                    st.session_state.update(uid=uid, ver=ver)
                    st.rerun()
                except security.AuthError as e:
                    st.error(str(e))
        with register, st.form("register"):
            st.caption("An administrator approves each registration before first sign-in.")
            name = st.text_input("Full name", max_chars=80, help="As it should appear on your assessment record")
            email = st.text_input("E-mail", max_chars=120, help="One account per address; stored encrypted")
            username = st.text_input("Choose a username", max_chars=32, help="3 to 32 letters, digits, . _ -")
            p1 = st.text_input("Password (10+ characters, mixed case, digit, symbol)", type="password", max_chars=128)
            p2 = st.text_input("Repeat password", type="password", max_chars=128)
            st.caption("Data protection: your name, e-mail, answers, files and feedback are encrypted and used only "
                       "for this course. Activity is logged. You may ask the administrator to correct or erase your data. "
                       "Screens are watermarked with your user ID.")
            agree = st.checkbox("I agree that my name, e-mail, answers and scores are stored for assessment.")
            if st.form_submit_button("Submit registration", width="stretch"):
                if p1 != p2:
                    st.error("Passwords do not match.")
                elif not agree:
                    st.error("Consent is required to register.")
                else:
                    try:
                        security.register(username, name, email, p1)
                        st.success("Registered. You can sign in once an administrator approves you.")
                    except security.AuthError as e:
                        st.error(str(e))


def password(user, forced=False):
    if forced:
        theme.hero("Account", "You must set a new password to continue.", "🔑")
    with st.form("pw", clear_on_submit=True):
        old = st.text_input("Current (or temporary) password", type="password")
        new = st.text_input("New password", type="password")
        again = st.text_input("Repeat new password", type="password")
        if st.form_submit_button("Change password", type="primary"):
            try:
                if new != again:
                    raise security.AuthError("Passwords do not match.")
                security.change_password(user["id"], old, new)
                st.session_state["ver"] += 1
                st.success("Password changed.")
                if forced:
                    st.rerun()
            except security.AuthError as e:
                st.error(str(e))
