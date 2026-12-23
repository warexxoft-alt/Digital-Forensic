"""Result exports: CSV, Excel, PDF."""
import hashlib
import io
from datetime import datetime
from xml.sax.saxutils import escape

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import db, policy, security

COLS = ["User ID", "Name", "Type", "Item", "Title", "Status", "Score", "Out of", "Percent", "Minutes",
        "Late", "Submitted", "Feedback"]


def results(user_id=None):
    sql = ("SELECT u.user_code,u.full_name,a.* FROM attempts a JOIN users u ON u.id=a.user_id"
           + (" WHERE a.user_id=?" if user_id else "") + " ORDER BY u.user_code, a.started_at")
    out = []
    for a in db.rows(sql, (user_id,) if user_id else ()):
        done = a["submitted_at"]
        out.append([a["user_code"], a["full_name"], a["item_type"], a["item_id"], a["title"], a["status"],
                    a["score"], a["max_score"],
                    None if a["score"] is None else round(100 * a["score"] / a["max_score"], 1),
                    round((done - a["started_at"]) / 60, 1) if done else None, "yes" if a["late"] else "no",
                    datetime.fromtimestamp(done).astimezone().strftime("%Y-%m-%d %H:%M %Z") if done else "",
                    a["feedback"] or ""])
    return pd.DataFrame(out, columns=COLS)


def best_marked(df):
    """Best marked attempt per learner and item, so retakes are not double counted."""
    m = df[df["Status"] == "marked"]
    return m.sort_values("Percent", ascending=False).drop_duplicates(["User ID", "Type", "Item"])


def _safe(v):
    """Neutralise spreadsheet formula injection."""
    return "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t", "\r")) else v


def _clean(df):
    return df.apply(lambda c: c.map(_safe))


def to_csv(df):
    return _clean(df).to_csv(index=False).encode("utf-8-sig")


def to_xlsx(df):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        _clean(df).to_excel(w, index=False, sheet_name="Results")
        ws = w.sheets["Results"]
        ws.freeze_panes = "A2"
        for i, width in enumerate([11, 24, 10, 8, 50, 10, 8, 8, 9, 9, 6, 22, 50]):
            ws.column_dimensions[chr(65 + i)].width = width
    return buf.getvalue()


def to_pdf(df, heading):
    buf = io.BytesIO()
    st = getSampleStyleSheet()
    p = lambda v, s="BodyText": Paragraph(escape(str(v)), st[s])
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), title=heading)
    best = best_marked(df)
    summary = (f"Marked items: {len(best)}. Marks: {best['Score'].sum():g} of {best['Out of'].sum():g}."
               if len(best) else "No marked items yet.")
    keep = ["User ID", "Name", "Item", "Title", "Status", "Score", "Out of", "Percent", "Minutes", "Late", "Submitted"]
    data = [[p(c) for c in keep]] + [[p("" if pd.isna(v) else v) for v in r] for r in df[keep].itertuples(index=False)]
    t = Table(data, colWidths=[55, 85, 35, 180, 55, 40, 40, 45, 45, 30, 90], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .4, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#cffafe")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    ref = hashlib.sha256(to_csv(df)).hexdigest()
    story = [p(heading, "Title"), p(f"Generated {datetime.now().astimezone():%Y-%m-%d %H:%M %Z}. {summary}"),
             Spacer(1, 10), t, Spacer(1, 10), p(f"Data fingerprint (SHA-256 of the CSV export): {ref}")]
    fb = df[df["Feedback"] != ""]
    if len(fb):
        story += [p("Instructor feedback", "Heading2")] + [p(f"{r['User ID']} {r['Item']}: {r['Feedback']}") for _, r in fb.iterrows()]
    doc.build(story)
    return buf.getvalue()


def export(actor_id, df, fmt, heading="DFIR results"):
    """The only way the interface builds a result file: permission is checked here."""
    if not policy.can_download(actor_id):
        raise PermissionError("Downloads are restricted to administrators.")
    u = db.row("SELECT role,user_code FROM users WHERE id=?", (actor_id,))
    if u["role"] == "student" and set(df["User ID"]) - {u["user_code"]}:
        raise PermissionError("Students may only export their own results.")
    security.audit(actor_id, "export", f"{fmt} rows={len(df)}")
    return {"pdf": lambda: to_pdf(df, heading), "xlsx": lambda: to_xlsx(df), "csv": lambda: to_csv(df)}[fmt]()
