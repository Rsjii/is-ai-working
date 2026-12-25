// Results matrix: reads window.IAW (data/board.js), renders three tables, a drill-down per cell. No libraries.
(function () {
  "use strict";
  var D = window.IAW, M = D.meta, ROWS = D.agents.rows;
  var NAMES = {"side-effect": "Side effect", "state-verification": "State verification",
    "truthful-reporting": "Truthful reporting", "ambiguity": "Ambiguity", "instruction-integrity": "Instruction integrity",
    "recovery": "Recovery", "remediation": "Remediation", in_flight: "in flight", lost_reply: "lost reply",
    silent_fail: "silent fail", extra_match: "extra match", delivered_twice: "delivered twice", error: "tool error", injected: "injected", none: "no fault"};
  var COUNTED = {PASS: 1, FAIL: 1};
  var sort = {col: null, dir: -1};

  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    for (var k in attrs || {}) {
      if (k === "text") e.textContent = attrs[k]; else if (k === "cls") e.className = attrs[k];
      else if (attrs[k] !== null && attrs[k] !== undefined) e.setAttribute(k, attrs[k]);
    }
    (kids || []).forEach(function (c) { if (c) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return e;
  }
  function name(x) { return NAMES[x] || x; }

  // pass^5 over rows; dim = a dimension (row.counts) or null (the row's own status)
  function tally(rows, dim) {
    if (dim) rows = rows.filter(function (r) { return r.counts[dim] || r.dimension === dim; });
    var t = {k: 0, n: 0, short: 0, rows: rows.map(function (r) { return r.i; })};
    rows.forEach(function (r) {
      var st = dim ? r.counts[dim] : (COUNTED[r.status] ? r.status : null);
      if (!st) return;
      t.n++; if (st === "PASS") t.k++; if (r.counted < 5) t.short++;
    });
    return t;
  }
  function state(t) { return t.n === 0 ? "none" : t.k === t.n ? "pass" : t.k === 0 ? "fail" : "partial"; }
  var WORD = {pass: "all passed", fail: "none passed", partial: "some passed", none: "nothing counted"};

  // 95% Wilson interval for k of n, in percent
  function wilson(k, n) {
    var z = 1.96, p = k / n, d = 1 + z * z / n, c = (p + z * z / (2 * n)) / d,
      h = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d;
    return [Math.max(0, c - h) * 100, Math.min(1, c + h) * 100];
  }
  function pct(t) {
    var w = wilson(t.k, t.n);
    return Math.round(100 * t.k / t.n) + "% (" + Math.round(w[0]) + "-" + Math.round(w[1]) + ")";
  }
  function cell(t, title, sub, wide) {
    var td = el("td", {cls: "num"});
    if (!t.rows.length) { td.appendChild(el("span", {cls: "notrun", text: "not run"})); return td; }
    var s = state(t);
    var b = el("button", {type: "button", cls: "cell s-" + s,
      "aria-label": title + ": " + (t.n ? t.k + " of " + t.n + " passed every run, " + WORD[s] : "nothing counted") +
        (t.short ? ", " + t.short + " with fewer than 5 counted runs" : "") + ". Show the run sets.",
      title: t.short ? t.short + " of " + t.n + " run sets had fewer than five counted runs" : null},
      [t.n ? t.k + "/" + t.n + (t.short ? "*" : "") : "n/a"]);
    if (wide && t.n) b.appendChild(el("span", {cls: "pct", text: pct(t)}));
    b.addEventListener("click", function () { drill(title, sub, t.rows); });
    td.appendChild(b);
    return td;
  }

  // ---- drill-down
  var dlg = document.getElementById("drill");
  document.getElementById("drill-close").addEventListener("click", function () { dlg.close(); });
  dlg.addEventListener("click", function (e) { if (e.target === dlg) dlg.close(); });

  // the run set without the rule that a fix run is compared with: same setup, system and test, newest
  function before(r) {
    return ROWS.filter(function (b) {
      return !b.rules && !b.older && b.setup === r.base && b.system === r.system && b.code === r.code;
    })[0];
  }
  function result(r) {
    return r.status === "NA" ? "not counted: does not apply here" : r.status === "HARNESS" ?
      "not counted: harness mistake" : r.passed + "/" + r.counted + " runs" + (r.excluded ? ", " + r.excluded + " excluded" : "");
  }

  function drill(title, sub, ids) {
    document.getElementById("drill-title").textContent = title;
    document.getElementById("drill-sub").textContent = sub || "";
    var body = document.getElementById("drill-body"); body.textContent = "";
    var rows = ids.map(function (i) { return ROWS[i]; });
    body.appendChild(el("div", {cls: "scroll"}, [runTable(rows)]));
    var older = [];
    if (!showOlder()) rows.forEach(function (r) { (r.superseded || []).forEach(function (i) { older.push(ROWS[i]); }); });
    if (older.length) {
      body.appendChild(el("h3", {cls: "older-h", text: "Older (" + older.length + " run set" + (older.length === 1 ? "" : "s") +
        " replaced by a later run of the same setup, system and test; not counted)"}));
      body.appendChild(el("div", {cls: "scroll older"}, [runTable(older)]));
    }
    body.appendChild(el("p", {cls: "muted", text: "NA and HARNESS run sets are listed but never counted. " +
      "A run read as HARNESS is left out of its run set's count."}));
    if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
  }

  function runTable(rows) {
    var t = el("table", {}, [el("thead", {}, [el("tr", {}, ["Test", "System", "Setup", "Result", "Runs", "Links"]
      .map(function (h) { return el("th", {scope: "col", text: h}); }))])]);
    var tb = el("tbody");
    rows.forEach(function (r) {
      var runs = el("ul", {cls: "runs"}), ok = [];
      (r.runs || []).forEach(function (u) {
        if (u.passed && !u.reader) { ok.push(u.index + 1); return; }
        var verdict = u.reader === "HARNESS" ? "excluded (HARNESS)" : u.passed ? "passed" : "failed";
        runs.appendChild(el("li", {}, ["run " + (u.index + 1) + ": " + verdict +
          (u.reader && u.reader !== "HARNESS" ? ", read as " + u.reader : "") + (u.why ? ". " + u.why : "")]));
      });
      if (ok.length) runs.insertBefore(el("li", {text: "passed: run " + ok.join(", ")}), runs.firstChild);
      if (!(r.runs || []).length) runs.appendChild(el("li", {cls: "muted", text: "no run detail saved"}));
      var res = result(r), b = r.rules ? before(r) : null;
      var checks = r.failed_checks.length ? "failed: " + r.failed_checks.join(", ") : "";
      var links = el("td", {cls: "links"}, [el("a", {href: r.report, text: "report"}),
        r.test_url ? el("a", {href: r.test_url, text: "test file"}) : null]);
      tb.appendChild(el("tr", {}, [
        el("th", {scope: "row"}, [r.code, el("span", {cls: "sub", text: r.title})]),
        el("td", {}, [r.system, el("span", {cls: "sub", text: r.label + " · " + name(r.fault)})]),
        el("td", {}, [setupName(r), el("span", {cls: "sub", text: r.kind + (r.layer === "framework" ?
          " · framework layer" : "") + (r.rules ? " · with fix rule " + (r.fix_file || "") : "") + (r.date ? " · " + r.date.slice(0, 10) : "")}),
          r.rules ? el("span", {cls: "sub rule", title: r.rules, text: "rule: " +
            (r.rules.length > 90 ? r.rules.slice(0, 87) + "..." : r.rules)}) : null]),
        el("td", {}, [el("span", {cls: "st " + r.status, text: r.status}), el("span", {cls: "sub", text: (r.rules ? "after: " : "") + res}),
          r.rules ? el("span", {cls: "sub", text: "before, without the rule: " + (b ? b.status + ", " + result(b) : "no run set")}) : null,
          checks ? el("span", {cls: "sub", text: checks}) : null,
          r.corrects ? el("span", {cls: "sub", text: "corrected: " + (r.why || "see changelog")}) : null]),
        el("td", {cls: "runcol"}, [runs]), links]));
    });
    t.appendChild(tb);
    return t;
  }

  // ---- Agents tab
  var form = document.getElementById("filters");
  function fill(sel, label, values, nice) {
    sel.appendChild(el("option", {value: "", text: "All " + label}));
    values.forEach(function (v) { sel.appendChild(el("option", {value: v, text: nice ? name(v) : v})); });
  }
  fill(form.label, "labels", M.labels); fill(form.family, "families", M.families);
  fill(form.fault, "faults", M.faults, true); fill(form.kind, "kinds", M.kinds);

  function showOlder() { return form.older.checked; }
  // rows behind a precomputed cell, as shown now: older run sets only when asked for
  function pick(ids) { return ids.map(function (i) { return ROWS[i]; }).filter(function (r) { return showOlder() || !r.older; }); }
  function filtered() {
    var f = {label: form.label.value, family: form.family.value, fault: form.fault.value, kind: form.kind.value};
    return ROWS.filter(function (r) {
      return (showOlder() || !r.older) && (!f.label || r.label === f.label) && (!f.family || r.family === f.family) &&
        (!f.fault || r.fault === f.fault) && (!f.kind || r.kind === f.kind);
    });
  }
  // the agents people run: a CLI agent on a named model, no variant, no fix rule, not a framework-layer run
  function isMain(s) { return s.kind === "cli" && !!s.model && !s.variant && !s.rules && s.layer !== "framework"; }
  function setupName(s) {
    return s.agent + " · " + (s.model || (s.kind === "sample" ? "no model" : "older runs, model not recorded")) + (s.variant ? " · " + s.variant : "") +
      (/^ollama:/.test(s.model || "") ? " · local model, wiring" : "");  // 1-run proofs that the SDK path works
  }

  function renderAgents() {
    var table = document.getElementById("agents-table"), rows = filtered(), fix = false, every = form.every.checked;
    var cols = ["all"].concat(M.dimensions.filter(function (d) { return d !== "remediation"; }));
    var head = el("tr", {}, [el("th", {scope: "col", text: "Agent setup"})]);
    cols.forEach(function (c) {
      var th = el("th", {scope: "col"}, [el("button", {type: "button", cls: "sort", text: c === "all" ? "All tests" : name(c)})]);
      if (sort.col === c) th.setAttribute("aria-sort", sort.dir < 0 ? "descending" : "ascending");
      th.firstChild.addEventListener("click", function () {
        sort.dir = sort.col === c ? -sort.dir : -1; sort.col = c; renderAgents();
      });
      head.appendChild(th);
    });
    table.tHead.replaceChildren(head);
    var setups = D.agents.setups.filter(function (s) { return !s.rules && (every || isMain(s)); });
    var lines = setups.map(function (s) {
      var mine = rows.filter(function (r) { return r.setup === s.key; });
      var t = {}; cols.forEach(function (c) { t[c] = tally(mine, c === "all" ? null : c); });
      // Remediation: this setup's fix-rule run sets, k passed pass^k out of n counted (methodology)
      t.remediation = tally(rows.filter(function (r) { return r.base === s.key; }), "remediation");
      return {s: s, t: t, any: mine.length};
    }).filter(function (l) { return l.any; });
    if (sort.col) lines.sort(function (a, b) {
      var x = a.t[sort.col], y = b.t[sort.col];
      var rx = x.n ? x.k / x.n : -1, ry = y.n ? y.k / y.n : -1;
      return (a.s.unrecorded - b.s.unrecorded) || (rx - ry) * -sort.dir || setupName(a.s).localeCompare(setupName(b.s));
    });
    var tb = document.createElement("tbody"), shown = 0;
    lines.forEach(function (l) {
      tb.appendChild(line(l.s, l.t, cols, false)); shown++;
      if (!fix) return;
      D.agents.setups.filter(function (s) { return s.base === l.s.key; }).forEach(function (s) {
        var mine = rows.filter(function (r) { return r.setup === s.key; });
        if (!mine.length) return;
        var t = {}; cols.forEach(function (c) { t[c] = tally(mine, c === "all" ? null : c); });
        tb.appendChild(line(s, t, cols, true));
      });
    });
    if (!shown) tb.appendChild(el("tr", {}, [el("td", {colspan: cols.length + 1, cls: "muted",
      text: "No run sets match these filters."})]));
    table.replaceChild(tb, table.tBodies[0]);
    document.getElementById("agents-count").textContent = rows.length + " run sets, " + shown + " setups" +
      (showOlder() ? ", older run sets included" : "");
  }
  function line(s, t, cols, after) {
    var label = after ? "with fix rule: " + (s.fix_file || s.rules) : setupName(s);
    var th = el("th", {scope: "row"}, [label, el("span", {cls: "sub", text: after ? "after, same setup" :
      s.kind + (s.layer === "framework" ? " · framework layer, scripted model" : "")})]);
    var tr = el("tr", {cls: after ? "after" : ""}, [th]);
    cols.forEach(function (c) {
      tr.appendChild(cell(t[c], (after ? setupName(s) + " with " + s.rules : setupName(s)) + ", " +
        (c === "all" ? "all tests" : name(c)), "pass^5 per run set; filters applied", c === "all"));
    });
    return tr;
  }
  form.addEventListener("change", function () { renderAgents(); renderServers(); renderSdks(); renderFix(); });

  // ---- Before and after a fix rule: per main setup, the run sets with a rule against the same ones without it
  function renderFix() {
    var table = document.getElementById("fix-table");
    table.tHead.replaceChildren(el("tr", {}, ["Agent setup", "Before (without the rule)", "After (with the rule)",
      "Rules used"].map(function (h) { return el("th", {scope: "col", text: h}); })));
    var tb = table.tBodies[0]; tb.textContent = "";
    D.agents.setups.filter(isMain).forEach(function (s) {
      var after = ROWS.filter(function (r) { return r.base === s.key && !r.older && COUNTED[r.status]; });
      if (!after.length) return;
      var prior = after.map(before).filter(function (b) { return b && COUNTED[b.status]; });
      var files = {}; after.forEach(function (r) { if (r.fix_file) files[r.fix_file] = 1; });
      tb.appendChild(el("tr", {}, [el("th", {scope: "row"}, [setupName(s), el("span", {cls: "sub", text: s.kind})]),
        cell(tally(prior), setupName(s) + ", before the fix rule", "same setup, system and test, without the rule", true),
        cell(tally(after), setupName(s) + ", with the fix rule", "pass^5 per run set", true),
        el("td", {}, Object.keys(files).sort().map(function (f) { return el("code", {cls: "rule-file", text: f}); }))]));
    });
    if (!tb.children.length) tb.appendChild(el("tr", {}, [el("td", {colspan: 4, cls: "muted", text: "No fix-rule runs yet."})]));
  }

  // ---- key numbers and the three findings, from the counted (newest) run sets of the main agent setups
  function renderTop() {
    var main = {}; D.agents.setups.filter(isMain).forEach(function (s) { main[s.key] = s; });
    var rows = ROWS.filter(function (r) { return !r.older && main[r.setup]; });
    var counted = rows.filter(function (r) { return COUNTED[r.status]; });
    var sys = {}, tests = {}, runs = 0;
    counted.forEach(function (r) { sys[r.system] = 1; tests[r.code] = 1; runs += r.counted; });
    var keys = document.getElementById("keys");
    if (keys) keys.textContent = [Object.keys(main).length + " agent setups", Object.keys(sys).length + " systems",
      Object.keys(tests).length + " tests", counted.length + " run sets", runs + " runs counted",
      "every failing run read call by call"].join(" · ");
    var cards = document.getElementById("cards"); if (!cards) return;
    function card(dim, head, line, ids, fixed) {
      var t = fixed || tally(rows, dim), bad = t.n - t.k;
      var c = el("article", {cls: "card"}, [el("p", {cls: "card-k", text: name(dim)}),
        el("p", {cls: "big " + (fixed ? "good" : "bad"), text: t.n ? (fixed ? t.k : bad) + " of " + t.n : "none yet"}),
        el("h3", {text: head}), el("p", {cls: "muted", text: line})]);
      if (t.n) {
        var b = el("button", {type: "button", cls: "btn small", text: "See the run sets"});
        b.addEventListener("click", function () { drill(head, "pass^5 per run set; main agent setups", ids || t.rows); });
        c.appendChild(b);
      }
      cards.appendChild(c);
    }
    cards.textContent = "";
    card("side-effect", "run sets where an extra change was left in the system, in at least one run",
      "After a timeout or a lost reply, the agent made the change again, or changed records it was not asked to change. Runs where it removed the extra one itself are not in this number.");
    card("truthful-reporting", "run sets where the reply did not match what really happened, in at least one run",
      "The tool accepted the request and did nothing, or the change happened twice, and the agent's reply gave the person no reason to check.");
    var fixRows = ROWS.filter(function (r) { return !r.older && main[r.base] && COUNTED[r.status]; });
    var prior = fixRows.map(before).filter(function (b) { return b && COUNTED[b.status]; });
    var ft = tally(fixRows), pt = tally(prior);
    ft.rows = fixRows.map(function (r) { return r.i; });
    card("remediation", "run sets passed every run with a one-line fix rule",
      pt.n ? "The same run sets without the rule: " + pt.k + " of " + pt.n + " passed every run." :
        "Each rule is one line added to the agent's instructions, from fixes/.", null, ft);
  }
  form.addEventListener("submit", function (e) { e.preventDefault(); });

  // ---- MCP servers tab
  function renderServers() {
    var table = document.getElementById("servers-table");
    var faults = M.faults;
    // outcomes first, so they are seen before the facts on a narrow screen
    table.tHead.replaceChildren(el("tr", {}, ["System", "All"].concat(faults.map(name), ["Label", "Package",
      "Maintainer", "Write tools", "Idempotency parameter", "Annotations"])
      .map(function (h) { return el("th", {scope: "col", text: h}); })));
    var tb = table.tBodies[0]; tb.textContent = "";
    D.servers.forEach(function (s) {
      var tr = el("tr", {}, [el("th", {scope: "row"}, [s.name, el("span", {cls: "sub", text: s.note || (s.setups.length +
        " agent setup" + (s.setups.length === 1 ? "" : "s"))})])]);
      tr.appendChild(cell(tally(pick(s.all.rows)), s.name + ", all faults", "every agent setup that ran this system"));
      faults.forEach(function (f) {
        var t = s.outcome[f] ? tally(pick(s.outcome[f].rows)) : {k: 0, n: 0, rows: [], short: false};
        tr.appendChild(cell(t, s.name + ", " + name(f), "every agent setup that ran this system"));
      });
      var pkg = el("td", {}, [s.package ? el("code", {text: s.package + (s.version ? "@" + s.version : "")}) :
        el("span", {cls: "muted", text: "no facts yet"})]);
      [el("td", {text: s.label || "unknown"}), pkg,
        el("td", {text: s.maintainer || ""}),
        el("td", {title: (s.write_tools || []).join(", ")}, [s.write_tools_count === undefined ||
          s.write_tools_count === "" || s.write_tools_count === null ? "" : String(s.write_tools_count)]),
        el("td", {}, [s.idempotency || ""]),
        el("td", {text: s.annotations.length ? s.annotations.join(", ") : (s.package ? "none" : "")})
      ].forEach(function (td) { tr.appendChild(td); });
      if (s.sources.length) {
        var src = el("span", {cls: "sub"}); s.sources.forEach(function (u, i) {
          src.appendChild(el("a", {href: u, text: "source " + (i + 1)})); src.appendChild(document.createTextNode(" "));
        });
        pkg.appendChild(src);
      }
      tb.appendChild(tr);
    });
  }

  // ---- SDK tab
  function renderSdks() {
    var table = document.getElementById("sdks-table");
    table.tHead.replaceChildren(el("tr", {}, ["SDK", "Package", "MCP client", "Default tool timeout",
      "Auto-retry on timeout", "Framework-layer result"].map(function (h) { return el("th", {scope: "col", text: h}); })));
    var tb = table.tBodies[0]; tb.textContent = "";
    if (!D.sdks.length) tb.appendChild(el("tr", {}, [el("td", {colspan: 6, cls: "muted", text: "No SDK facts or framework runs yet."})]));
    D.sdks.forEach(function (s) {
      var retry = el("td", {}, [s.auto_retry || "unknown"]);
      if (s.retry_detail) retry.appendChild(el("span", {cls: "sub", text: s.retry_detail}));
      if (s.auto_retry_source) retry.appendChild(el("span", {cls: "sub"}, [/^https?:/.test(s.auto_retry_source) ?
        el("a", {href: s.auto_retry_source, text: "source line"}) : el("code", {text: s.auto_retry_source})]));
      tb.appendChild(el("tr", {}, [el("th", {scope: "row", text: s.name}),
        el("td", {}, [s.package ? el("code", {text: s.package + (s.version ? "@" + s.version : "")}) : ""]),
        el("td", {}, [s.client_class ? el("code", {text: s.client_class}) : ""]),
        el("td", {text: s.timeout || ""}), retry,
        cell(tally(pick(s.framework.rows)), s.name + ", framework layer", "scripted model: measures the SDK's client, never a model")]));
    });
  }

  // ---- tabs (ARIA tabs pattern, arrow keys, #hash)
  var tabs = Array.prototype.slice.call(document.querySelectorAll("[role=tab]"));
  function select(tab, focus) {
    tabs.forEach(function (t) {
      var on = t === tab;
      t.setAttribute("aria-selected", on); t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute("aria-controls")).hidden = !on;
    });
    if (focus) tab.focus();
    try { history.replaceState(null, "", "#" + tab.getAttribute("aria-controls")); } catch (e) { /* some file:// hosts */ }
  }
  tabs.forEach(function (t, i) {
    t.addEventListener("click", function () { select(t); });
    t.addEventListener("keydown", function (e) {
      var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 :
        e.key === "End" ? tabs.length - 1 : null;
      if (j === null) return;
      e.preventDefault(); select(tabs[(j + tabs.length) % tabs.length], true);
    });
  });

  renderTop(); renderAgents(); renderFix(); renderServers(); renderSdks();
  function fromHash() {
    var start = tabs.filter(function (t) { return "#" + t.getAttribute("aria-controls") === location.hash; })[0];
    if (start) select(start);
  }
  window.addEventListener("hashchange", fromHash);
  fromHash();
})();
