"""The retry-safety pages of the results site, from results/mcp-retry-safety/. Facts read from source, never runs."""
import csv
import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "results" / "mcp-retry-safety"
TWICE = {"two": ("Done twice", "s-fail"), "depends": ("Depends on input", "s-partial"), "unknown": ("Unknown", "s-none"),
         "error": ("Refused", "s-pass"), "one": ("Stays one", "s-pass")}
HINTS = {"ok": "correct", "wrong": "contradicts the code", "conservative": "safer than needed", "not_set": "not set"}


def load(folder=FOLDER):
    with (folder / "tools.csv").open(encoding="utf-8", newline="") as f:
        return json.loads((folder / "servers.json").read_text(encoding="utf-8")), list(csv.DictReader(f))


def cell(kind, text):
    return f'<span class="cell {TWICE[kind][1]}">{escape(str(text))}</span>'


def table(head, rows):
    return ('<div class="scroll"><table><thead><tr>' + "".join(f'<th scope="col">{escape(h)}</th>' for h in head) +
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")


def index(servers, tools, repo):
    order = ("two", "depends", "unknown", "error", "one")
    rows = []
    for s in sorted(servers, key=lambda s: -s["tools"]):
        shown = [cell(k, s["twice"][k]) if s["twice"].get(k) else "0" for k in order]
        counts = "".join('<td class="num">' + c + "</td>" for c in shown)
        name, title, how = s["name"], escape(s["title"]), "read and run" if s["ran"] else "read"
        rows.append(f'<tr><th scope="row"><a href="server-{name}.html">{title}</a>'
                    f'<span class="sub">{how}</span></th>'
                    f'<td class="num">{s["tools"]}</td>{counts}<td>{escape(s["resends"]["value"])}</td>'
                    f'<td class="num">{s["wrong_hints"]}</td></tr>')
    total, keyed = len(tools), sum(s["accepts_key"] for s in servers)
    unsure = sum(s["says_unknown"] for s in servers)
    twice = sum(s["twice"].get("two", 0) for s in servers)
    return f"""<h1>Can an agent retry safely?</h1>
<p class="lede">The change went through, the reply was lost, and the agent asks again. What do official MCP servers do?</p>
<p class="stamp">15 products · {total} tools that change something · code read on 24 and 25 December 2026</p>
<div class="framing"><p><strong>Read from source, not from runs.</strong> Only Redis and MongoDB were also run. This is an audit,
not a ranking: a server with more tools has more of everything. <a href="{repo}/tree/main/results/mcp-retry-safety">Data and method</a>.</p></div>
<ul>
<li><strong>{keyed} of {total}</strong> tools lets the agent mark a second request as a retry.</li>
<li><strong>{twice} of {total}</strong> tools make the change a second time.</li>
<li><strong>{unsure} of {total}</strong> tools tell the agent that the outcome is not known.</li>
</ul>
<h2>Servers</h2>
{table(["Server", "Tools", *(TWICE[k][0] for k in order), "Resends by itself", "Wrong hints"], rows)}"""


def server(s, tools, repo):
    mine = sorted((t for t in tools if t["server"] == s["name"]), key=lambda t: list(TWICE).index(t["sent_twice"]))
    rows = []
    for t in mine:
        look = "<code>" + escape(t["check_with"]) + "</code>" if t["check_with"] else "none found"
        rows.append('<tr><th scope="row"><code>' + escape(t["tool"]) + "</code></th><td>" +
                    cell(t["sent_twice"], TWICE[t["sent_twice"]][0]) + "</td><td>" + escape(t["why"]) + "</td><td>" +
                    HINTS[t["hints_match"]] + "</td><td>" + look + '</td><td><a href="' + escape(t["proof"]) +
                    '">code</a></td></tr>')
    twice = s["twice"].get("two", 0)
    verdict = (f"{twice} of {s['tools']} tools that change something make the change a second time." if s["tools"]
               else "Every tool of this server only reads, so a retry is safe.")
    ran = (f' We also ran it: <a href="{repo}/tree/main/results/redis-duplicate-writes">see the result</a>.'
           if s["ran"] else " We did not run it.")
    known = "".join(f'<li><a href="{escape(k["url"])}">{escape(k["title"])}</a> ({escape(k["state"])})</li>' for k in s["known"])
    listed = lambda items: "<ul>" + "".join(f"<li>{escape(x)}</li>" for x in items) + "</ul>"
    return f"""<p><a href="servers.html">All servers</a></p>
<h1>{escape(s["title"])} MCP server: is a retry safe?</h1>
<p class="lede">{escape(verdict)}</p>
<p class="stamp"><a href="https://github.com/{escape(s["repo"])}/tree/{escape(s["commit"])}">{escape(s["repo"])}@{escape(s["commit"][:10])}</a> · {escape(s["code_date"])}</p>
<div class="framing"><p>Read from the server's source.{ran}</p></div>
<h2>The server itself</h2>
<ul><li><strong>Sends a request again by itself:</strong> {escape(s["resends"]["value"])}. {escape(s["resends"]["detail"])}</li>
<li><strong>Time limit:</strong> {escape(s["timeout"]["value"])}. {escape(s["timeout"]["detail"])}</li>
<li><strong>Idempotency key:</strong> {escape(s["key"])}</li></ul>
""" + (f"""<h2>Every tool that changes something</h2>
<p class="muted">The situation: the first call succeeded, its reply was lost, and the same call is sent again.</p>
{table(["Tool", "Second call", "Why", "Safety hints", "Check first with", "Proof"], rows)}
""" if rows else "") + f"<h2>A fix</h2>{listed(s['fix'])}" + (f"<h2>Reported by others</h2><ul>{known}</ul>" if known else "") + (
        f"<h2>What we are not certain of</h2>{listed(s['doubts'])}" if s["doubts"] else "") + (
        f'<p>Something wrong here? <a href="{repo}/issues/new/choose">Tell us</a>, and we will correct it in public.</p>')


def build(out, page, meta, repo, folder=FOLDER):
    """Write servers.html and one page per server. `page` is board.page. Returns the number of pages."""
    servers, tools = load(folder)
    foot = "Read from the source of each server, with a link to every line."
    write = lambda name, title, body: (Path(out) / name).write_text(page(name, title, body, meta, foot=foot), encoding="utf-8")
    write("servers.html", "Can an agent retry safely?", index(servers, tools, repo))
    for s in servers:
        write(f"server-{s['name']}.html", f"{s['title']} MCP server: is a retry safe?", server(s, tools, repo))
    return len(servers) + 1
