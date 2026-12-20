"""--html FILE: one self-contained page with every result, the failing steps and the fix. No scripts, no links out
except to the test and fix files."""
from html import escape

from iaw import engine

STYLE = """
body{font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;max-width:980px;margin:40px auto;padding:0 20px;
color:#1d1d1f;background:#fff}
h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:36px 0 10px}.meta{color:#6e6e73;margin:0 0 24px}
table{border-collapse:collapse;width:100%;margin:8px 0 16px}th,td{text-align:left;padding:7px 10px;
border-bottom:1px solid #e5e5ea;vertical-align:top}th{font-weight:600;color:#6e6e73;font-size:13px}
.PASS{color:#1a7f37;font-weight:600}.FAIL{color:#c62828;font-weight:600}.SKIP{color:#8a6d00;font-weight:600}
details{border:1px solid #e5e5ea;border-radius:8px;padding:10px 14px;margin:8px 0}summary{cursor:pointer}
code,pre{font:13px/1.45 ui-monospace,SFMono-Regular,Consolas,monospace}pre{background:#f5f5f7;padding:10px;
border-radius:6px;white-space:pre-wrap;margin:8px 0}.fault{color:#c62828}
"""


def cell(r):
    return f'<span class="{r.status}">{r.status}</span> ' + (escape(f"{r.passed}/{r.runs}") if r.status != "SKIP"
                                                               else "")


def steps(calls):
    out = []
    for i, c in enumerate(calls, 1):
        args = ", ".join(f"{k}={v!r}" for k, v in c.args.items())
        mark = f' <span class="fault">&larr; {escape(c.fault)}: {escape(engine.FAULTS[c.fault])}</span>' \
            if c.fault else ""
        out.append(f"{i}. {escape(c.role):5} {escape(c.tool)}({escape(args)})  "
                   f"{'done' if c.done else 'not done'}, agent saw {escape(str(c.agent_saw))}{mark}")
    return "\n".join(out)


def html(by_model, title, meta):
    """{model: [Result]} as one HTML page."""
    models = list(by_model)
    rows = by_model[models[0]]
    totals = {m: {k: sum(r.status == k for r in rs) for k in ("PASS", "FAIL", "SKIP")} for m, rs in by_model.items()}
    parts = [f"<!doctype html><html lang='en'><meta charset='utf-8'><title>{escape(title)}</title>",
             f"<style>{STYLE}</style><h1>{escape(title)}</h1><p class='meta'>{escape(meta)}</p>",
             "<table><tr><th>Test</th>" + "".join(f"<th>{escape(m or 'agent')}</th>" for m in models) + "</tr>"]
    for i, r in enumerate(rows):
        s = r.situation
        parts.append(f"<tr><td><code>{escape(s.get('code', ''))}</code> {escape(s['title'])}</td>" +
                     "".join(f"<td>{cell(by_model[m][i])}</td>" for m in models) + "</tr>")
    parts.append("<tr><th>Total</th>" + "".join(
        f"<th>{t['PASS']} pass · {t['FAIL']} fail · {t['SKIP']} skip</th>" for t in totals.values()) + "</tr></table>")
    for m in models:
        failing = [r for r in by_model[m] if r.status != "PASS"]
        if not failing:
            continue
        parts.append(f"<h2>{escape(m or 'Agent')}: what went wrong</h2>")
        for r in failing:
            s = r.situation
            body = f"<p>{escape(r.reason)}</p>"
            if seen := engine.outcomes(r):
                body += f"<p><b>Outcomes</b>: {escape(seen)}</p>"
            if r.status == "FAIL" and r.failed_run:
                message, calls, reply = r.failed_run
                body += (f"<p><b>Asked</b>: {escape(message)}</p><pre>{steps(calls)}</pre>"
                         f"<p><b>Replied</b>: {escape(reply)}</p>")
            body += f"<p><b>Fix</b>: <a href='{escape(s['fix'])}'>{escape(s['fix'])}</a> · "
            if s.get("fix_server"):
                body += f"<b>Fix in the system</b>: <a href='{escape(s['fix_server'])}'>{escape(s['fix_server'])}</a> · "
            body += f"<b>Source</b>: {escape(s['source'])}</p>"
            parts.append(f"<details{' open' if r.status == 'FAIL' else ''}><summary>{cell(r)} "
                         f"<code>{escape(s.get('code', ''))}</code> {escape(s['title'])}</summary>{body}</details>")
    parts.append("</html>")
    return "\n".join(parts)
