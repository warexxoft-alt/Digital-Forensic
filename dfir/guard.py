"""Screen protections for non-administrators.

These are deterrents. A browser cannot stop screenshots, cameras or developer tools, so every screen
carries the viewer's identity, and exports and keys are enforced on the server instead.
"""
import html
import time
from urllib.parse import quote

import streamlit as st

_CSS = """
.stApp, .stApp *{-webkit-user-select:none!important;user-select:none!important;-webkit-touch-callout:none}
.stApp input, .stApp textarea{-webkit-user-select:text!important;user-select:text!important}
.stApp img{-webkit-user-drag:none;pointer-events:none}
[data-testid="stElementToolbar"],[data-testid="stCodeCopyButton"],[data-testid="stCodeToolbar"],
[data-testid="stHeaderActionElements"],[data-testid="stToolbar"] button[kind="header"]{display:none!important}
html.dfir-away .stApp{filter:blur(18px)}
@media print{body{display:none!important}}
"""

_JS = """<script>
(() => {
  window.__dfirOn = %s;
  if (!window.__dfirOn) document.documentElement.classList.remove('dfir-away');
  if (window.__dfirInstalled) return;
  window.__dfirInstalled = true;
  const stop = e => { if (window.__dfirOn) { e.preventDefault(); e.stopPropagation(); } };
  ['copy','cut','contextmenu','dragstart','beforeprint'].forEach(n => document.addEventListener(n, stop, true));
  const away = on => document.documentElement.classList.toggle('dfir-away', on && window.__dfirOn);
  window.addEventListener('blur', () => away(true));
  window.addEventListener('focus', () => away(false));
  document.addEventListener('keydown', e => {
    const k = (e.key || '').toLowerCase(), mod = e.ctrlKey || e.metaKey;
    const typing = /^(input|textarea)$/i.test(e.target.tagName);
    if ((mod && 'cxspu'.includes(k) && k.length === 1) || (mod && k === 'a' && !typing) || k === 'f12'
        || (mod && e.shiftKey && 'ijc'.includes(k))) stop(e);
  }, true);
  document.addEventListener('keyup', e => {
    if (window.__dfirOn && e.key === 'PrintScreen') {
      if (navigator.clipboard) navigator.clipboard.writeText('').catch(() => {});
      away(true); setTimeout(() => away(false), 1500);
    }
  }, true);
})();
</script>"""


def _watermark(label):
    svg = ("<svg xmlns='http://www.w3.org/2000/svg' width='420' height='240'><text x='10' y='160' "
           "transform='rotate(-24 210 120)' font-family='sans-serif' font-size='15' fill='rgb(148,163,184)' "
           f"fill-opacity='0.17'>{html.escape(label)}</text></svg>")
    return ('.stApp::after{content:"";position:fixed;inset:0;z-index:999999;pointer-events:none;'
            f'background-image:url("data:image/svg+xml,{quote(svg)}")}}')


def apply(user=None):
    admin = bool(user) and user["role"] == "admin"
    if not admin:
        mark = _watermark(f"{user['user_code']} {user['username']} {time.strftime('%Y-%m-%d %H:%M')}") if user else ""
        st.markdown(f"<style>{_CSS}{mark}</style>", unsafe_allow_html=True)
    st.html(_JS % ("false" if admin else "true"), unsafe_allow_javascript=True)
