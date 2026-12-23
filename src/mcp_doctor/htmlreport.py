"""The self-contained interactive HTML report.

The page is one file: inline CSS, a small vanilla script and no external
requests, so it renders identically from a local file, an air-gapped CI
artefact or an email attachment. Rendering is a pure function of the scorecard,
the audit report, the manifest and the protocol transcript, so two runs against
the same server produce byte-identical HTML.
"""

from __future__ import annotations

import html

from .version import __version__

# Friendly area names for the check-id prefixes used by the conformance suite.
CHECK_AREAS = {
    "INIT": "Handshake",
    "PROTO": "Protocol",
    "TOOLS": "Tools",
    "RES": "Resources",
    "PROMPT": "Prompts",
    "CAP": "Capabilities",
    "META": "Metadata",
    "CALL": "Tool call",
    "PERF": "Performance",
}

PILL_CLASSES = {"PASS": "pass", "WARN": "warn", "FAIL": "fail", "SKIP": "skip"}

CSS = """
:root {
  color-scheme: dark;
  --bg: #070b12; --bg-soft: #0c1320; --panel: #101827; --panel-2: #0d1422;
  --border: #1e2a3d; --border-soft: #172133;
  --text: #cbd5e1; --text-strong: #f8fafc; --muted: #8b9bb4; --faint: #64748b;
  --accent: #22d3ee; --accent-soft: rgba(34, 211, 238, .14);
  --green: #4ade80; --amber: #fbbf24; --red: #ff7b7b; --purple: #c084fc;
  --blue: #93c5fd; --grey: #9ca3af; --track: #1e293b;
  --shadow: 0 18px 46px rgba(2, 6, 23, .5);
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, "Cascadia Mono", monospace;
}
:root[data-theme="light"] {
  color-scheme: light;
  --bg: #eef2f8; --bg-soft: #e6edf7; --panel: #ffffff; --panel-2: #f5f8fc;
  --border: #d5e0ee; --border-soft: #e4ebf5;
  --text: #253449; --text-strong: #0b1220; --muted: #586a84; --faint: #7b8aa1;
  --accent: #0e7490; --accent-soft: rgba(14, 116, 144, .12);
  --green: #15803d; --amber: #b45309; --red: #dc2626; --purple: #7e22ce;
  --blue: #1d4ed8; --grey: #64748b; --track: #dbe4f0;
  --shadow: 0 12px 30px rgba(15, 23, 42, .08);
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body { margin: 0; background: var(--bg); color: var(--text);
       font: 15px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial,
             sans-serif;
       -webkit-font-smoothing: antialiased; }
code { font-family: var(--mono); font-size: 12.5px; color: var(--text-strong);
       background: var(--panel-2); border: 1px solid var(--border-soft); border-radius: 6px;
       padding: 1px 6px; }
.topbar { position: sticky; top: 0; z-index: 30; display: flex; align-items: center;
          justify-content: space-between; gap: 16px; padding: 12px 26px;
          background: rgba(7, 11, 18, .84); border-bottom: 1px solid var(--border);
          backdrop-filter: blur(10px); }
:root[data-theme="light"] .topbar { background: rgba(255, 255, 255, .86); }
.brand { display: flex; align-items: center; gap: 10px; font-family: var(--mono); font-size: 13px; }
.brand-mark { color: var(--accent); font-weight: 700; }
.brand-name { color: var(--text-strong); font-weight: 700; letter-spacing: .02em; }
.brand-ver { color: var(--faint); border: 1px solid var(--border); border-radius: 999px;
             padding: 1px 8px; font-size: 11px; }
.actions { display: flex; gap: 8px; }
.btn { font: inherit; font-size: 12.5px; color: var(--muted); background: var(--panel);
       border: 1px solid var(--border); border-radius: 999px; padding: 6px 14px; cursor: pointer; }
.btn:hover { color: var(--text-strong); border-color: var(--accent); }
.btn:focus-visible, .chip-btn:focus-visible, .copy-btn:focus-visible, .search:focus-visible,
.toc a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.wrap { max-width: 1100px; margin: 0 auto; padding: 26px 24px 72px; }
.hero { border: 1px solid var(--border); border-radius: 18px; padding: 26px 28px 24px;
        background: radial-gradient(900px 260px at 0% 0%, var(--accent-soft), transparent 62%),
                    var(--panel);
        box-shadow: var(--shadow); }
.eyebrow { font-size: 11px; letter-spacing: .18em; color: var(--faint); font-weight: 700; }
h1 { font-size: 30px; line-height: 1.2; margin: 8px 0 6px; color: var(--text-strong);
     letter-spacing: -.02em; }
.sub { color: var(--muted); font-size: 13.5px; margin: 0; }
.verdict { margin-top: 18px; border-radius: 10px; padding: 10px 14px; font-size: 13.5px;
           font-weight: 600; border: 1px solid transparent; display: flex; gap: 9px;
           align-items: center; }
.verdict::before { content: ""; width: 9px; height: 9px; border-radius: 50%;
                   background: currentColor; flex: none; }
.verdict.ok { color: var(--green); background: rgba(74, 222, 128, .1);
              border-color: rgba(74, 222, 128, .28); }
.verdict.warn { color: var(--amber); background: rgba(251, 191, 36, .1);
                border-color: rgba(251, 191, 36, .28); }
.verdict.bad { color: var(--red); background: rgba(255, 123, 123, .1);
               border-color: rgba(255, 123, 123, .3); }
.toc { display: flex; flex-wrap: wrap; gap: 8px; margin: 18px 0 0; }
.toc a { font-size: 12.5px; color: var(--muted); text-decoration: none;
         border: 1px solid var(--border); border-radius: 999px; padding: 5px 13px;
         background: var(--panel); }
.toc a:hover { color: var(--text-strong); border-color: var(--accent); }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 16px;
         margin-top: 18px; }
.card { background: var(--panel); border: 1px solid var(--border); border-radius: 16px;
        padding: 18px; box-shadow: var(--shadow); }
.card-head { display: flex; align-items: center; justify-content: space-between;
             margin-bottom: 12px; }
.label { color: var(--muted); font-size: 11px; letter-spacing: .16em; text-transform: uppercase;
         font-weight: 700; }
.grade { font-size: 11px; font-weight: 800; letter-spacing: .08em; border-radius: 999px;
         padding: 2px 10px; text-transform: uppercase; }
.grade-ok { background: rgba(74, 222, 128, .16); color: var(--green); }
.grade-warn { background: rgba(251, 191, 36, .16); color: var(--amber); }
.grade-bad { background: rgba(255, 123, 123, .18); color: var(--red); }
.grade-none { background: rgba(148, 163, 184, .16); color: var(--grey); }
.score-body { display: flex; align-items: center; gap: 18px; }
.ring-wrap { position: relative; width: 108px; height: 108px; flex: none; }
.ring { width: 108px; height: 108px; transform: rotate(-90deg); }
.ring circle { fill: none; stroke-width: 10; stroke-linecap: round; }
.ring .track { stroke: var(--track); }
.ring .value { transition: stroke-dashoffset .9s ease; }
.ring-text { position: absolute; inset: 0; display: flex; align-items: center;
             justify-content: center; font-size: 27px; font-weight: 800;
             color: var(--text-strong); letter-spacing: -.02em; }
.stats { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; flex: 1; min-width: 0; }
.stats li { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.dot { width: 8px; height: 8px; border-radius: 50%; flex: none; }
.dot.green { background: var(--green); }
.dot.amber { background: var(--amber); }
.dot.red { background: var(--red); }
.dot.purple { background: var(--purple); }
.dot.blue { background: var(--blue); }
.dot.grey { background: var(--grey); }
.dot.accent { background: var(--accent); }
.stat-label { color: var(--muted); }
.stat-value { margin-left: auto; color: var(--text-strong); font-weight: 700;
              font-variant-numeric: tabular-nums; }
.section { margin-top: 34px; }
.section-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
h2 { font-size: 13px; text-transform: uppercase; letter-spacing: .16em; color: var(--text-strong);
     margin: 0; font-weight: 700; }
.count { color: var(--faint); font-size: 12px; }
h3 { font-size: 12px; text-transform: uppercase; letter-spacing: .12em; color: var(--muted);
     margin: 22px 0 8px; font-weight: 700; }
.toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 12px 0 10px; }
.filters { display: flex; flex-wrap: wrap; gap: 6px; }
.chip-btn { font: inherit; font-size: 12.5px; color: var(--muted); background: var(--panel);
            border: 1px solid var(--border); border-radius: 999px; padding: 5px 11px;
            cursor: pointer; display: inline-flex; gap: 6px; align-items: center; }
.chip-btn .n { font-size: 11px; color: var(--faint); font-variant-numeric: tabular-nums; }
.chip-btn:hover { color: var(--text-strong); }
.chip-btn.is-active { background: var(--accent-soft); border-color: var(--accent);
                      color: var(--text-strong); }
.chip-btn.is-active .n { color: var(--accent); }
.search { flex: 1; min-width: 200px; font: inherit; font-size: 13px; color: var(--text);
          background: var(--panel); border: 1px solid var(--border); border-radius: 10px;
          padding: 7px 12px; }
.search::placeholder { color: var(--faint); }
.showing { color: var(--faint); font-size: 12px; font-variant-numeric: tabular-nums;
           white-space: nowrap; }
.table-wrap { border: 1px solid var(--border); border-radius: 14px; overflow-x: auto;
              background: var(--panel); box-shadow: var(--shadow); }
table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
th { text-align: left; color: var(--muted); font-weight: 700; font-size: 11px; letter-spacing: .1em;
     text-transform: uppercase; padding: 10px 12px; border-bottom: 1px solid var(--border);
     background: var(--panel-2); white-space: nowrap; }
td { padding: 10px 12px; border-bottom: 1px solid var(--border-soft); vertical-align: top; }
tbody tr:last-child td { border-bottom: 0; }
tbody tr:hover { background: rgba(148, 163, 184, .07); }
tbody tr[hidden] { display: none; }
.mono { font-family: var(--mono); font-size: 12.5px; }
.rule-id { color: var(--text-strong); font-weight: 600; white-space: nowrap; }
.area { color: var(--faint); font-size: 11px; letter-spacing: .06em; text-transform: uppercase;
        white-space: nowrap; }
.evidence { color: var(--muted); font-size: 12.5px; }
.fix { color: var(--green); font-size: 12.5px; }
.strong { color: var(--text-strong); }
#checks td:nth-child(3) { min-width: 240px; }
#findings td:nth-child(3) { min-width: 220px; }
.pill { display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 11px;
        font-weight: 800; letter-spacing: .06em; white-space: nowrap; }
.pass { background: rgba(74, 222, 128, .16); color: var(--green); }
.warn { background: rgba(251, 191, 36, .16); color: var(--amber); }
.fail { background: rgba(255, 123, 123, .18); color: var(--red); }
.skip { background: rgba(148, 163, 184, .16); color: var(--grey); }
.critical { background: rgba(192, 132, 252, .18); color: var(--purple); }
.high { background: rgba(255, 123, 123, .18); color: var(--red); }
.medium { background: rgba(251, 191, 36, .16); color: var(--amber); }
.low { background: rgba(96, 165, 250, .16); color: var(--blue); }
.info { background: rgba(148, 163, 184, .16); color: var(--grey); }
.empty { color: var(--green); font-size: 14px; background: rgba(74, 222, 128, .08);
         border: 1px solid rgba(74, 222, 128, .22); border-radius: 12px; padding: 12px 16px;
         margin: 12px 0 0; }
.no-match { color: var(--muted); font-size: 13px; padding: 14px 4px; }
.copy-btn { font: inherit; font-size: 11.5px; color: var(--muted); background: transparent;
            border: 1px solid var(--border); border-radius: 8px; padding: 3px 9px;
            cursor: pointer; white-space: nowrap; }
.copy-btn:hover { color: var(--text-strong); border-color: var(--accent); }
.copy-btn.is-done { color: var(--green); border-color: rgba(74, 222, 128, .4); }
.warn-box { border: 1px solid rgba(251, 191, 36, .3); background: rgba(251, 191, 36, .08);
            color: var(--amber); border-radius: 12px; padding: 10px 14px; font-size: 13px;
            margin-top: 12px; }
.warn-box ul { margin: 6px 0 0; padding-left: 18px; }
footer { margin-top: 46px; padding-top: 16px; border-top: 1px solid var(--border);
         color: var(--faint); font-size: 12px; display: flex; flex-wrap: wrap; gap: 6px;
         justify-content: space-between; }
@media (prefers-reduced-motion: reduce) { html { scroll-behavior: auto; }
  .ring .value { transition: none; } }
@media (max-width: 640px) { .wrap { padding: 18px 14px 56px; } .hero { padding: 20px; }
  h1 { font-size: 24px; } .topbar { padding: 10px 14px; } }
@media print {
  body { background: #ffffff; color: #111827; }
  .topbar, .toolbar, .toc, .copy-btn, .actions { display: none; }
  .table-wrap, .card, .hero { box-shadow: none; border-color: #d1d5db; }
  .table-wrap { overflow: visible; }
  .section { break-inside: avoid; }
}
"""

# Vanilla JS only, inline, no external resources: theme toggle, status/severity
# filters with text search, and copy-to-clipboard for findings.
SCRIPT = """
(function () {
  var root = document.documentElement;
  var toggle = document.getElementById('theme-toggle');
  function setTheme(theme) {
    root.setAttribute('data-theme', theme);
    if (toggle) { toggle.textContent = theme === 'dark' ? 'Light theme' : 'Dark theme'; }
    try { localStorage.setItem('mcp-doctor-theme', theme); } catch (err) {}
  }
  var stored = null;
  try { stored = localStorage.getItem('mcp-doctor-theme'); } catch (err) {}
  if (stored === 'light' || stored === 'dark') {
    setTheme(stored);
  } else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) {
    setTheme('light');
  }
  if (toggle) {
    toggle.addEventListener('click', function () {
      setTheme(root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
    });
  }
  var printers = document.querySelectorAll('[data-print]');
  for (var p = 0; p < printers.length; p++) {
    printers[p].addEventListener('click', function () { window.print(); });
  }
  function wire(sectionId, chipAttr, rowAttr, emptyId, visibleId) {
    var section = document.getElementById(sectionId);
    if (!section) { return; }
    var chips = section.querySelectorAll('[' + chipAttr + ']');
    var rows = section.querySelectorAll('tbody tr[' + rowAttr + ']');
    var input = section.querySelector('input[type="search"]');
    var empty = document.getElementById(emptyId);
    var visible = document.getElementById(visibleId);
    var active = 'all';
    function apply() {
      var term = input ? input.value.trim().toLowerCase() : '';
      var shown = 0;
      for (var i = 0; i < rows.length; i++) {
        var row = rows[i];
        var stateOk = active === 'all' || row.getAttribute(rowAttr) === active;
        var haystack = (row.getAttribute('data-search') || '').toLowerCase();
        var termOk = !term || haystack.indexOf(term) !== -1;
        row.hidden = !(stateOk && termOk);
        if (!row.hidden) { shown++; }
      }
      if (empty) { empty.hidden = shown !== 0; }
      if (visible) { visible.textContent = shown + ' of ' + rows.length; }
    }
    for (var c = 0; c < chips.length; c++) {
      chips[c].addEventListener('click', function () {
        active = this.getAttribute(chipAttr);
        for (var k = 0; k < chips.length; k++) {
          chips[k].classList.toggle('is-active', chips[k] === this);
        }
        apply();
      });
    }
    if (input) { input.addEventListener('input', apply); }
    apply();
  }
  wire('checks', 'data-status-filter', 'data-status', 'checks-empty', 'checks-visible');
  wire('findings', 'data-severity-filter', 'data-severity', 'findings-empty', 'findings-visible');
  function fallbackCopy(text) {
    var area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.top = '-1000px';
    document.body.appendChild(area);
    area.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (err) { ok = false; }
    document.body.removeChild(area);
    return ok;
  }
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(
        function () { return true; },
        function () { return fallbackCopy(text); }
      );
    }
    return Promise.resolve(fallbackCopy(text));
  }
  var copiers = document.querySelectorAll('[data-copy]');
  for (var b = 0; b < copiers.length; b++) {
    copiers[b].addEventListener('click', function () {
      var button = this;
      copyText(button.getAttribute('data-copy')).then(function (ok) {
        button.textContent = ok ? 'Copied' : 'Copy failed';
        button.classList.add('is-done');
        window.setTimeout(function () {
          button.textContent = 'Copy';
          button.classList.remove('is-done');
        }, 1400);
      });
    });
  }
})();
"""


def _esc(text: object) -> str:
    """Escape text for HTML content and attribute positions."""
    return html.escape(str(text), quote=True)


def _score_colour(score: int) -> str:
    """Hex colour for a 0-100 score, shared by the rings and the cards."""
    if score >= 85:
        return "#4ade80"
    if score >= 60:
        return "#fbbf24"
    return "#ff5f5f"


def _grade_class(score: int) -> str:
    """CSS class for the grade chip, matching the terminal thresholds."""
    if score >= 85:
        return "grade-ok"
    if score >= 50:
        return "grade-warn"
    return "grade-bad"


def _ring(score: int, label: str) -> str:
    """SVG ring gauge for a 0-100 score, drawn without any scripting."""
    radius = 52
    circumference = 2 * 3.141592653589793 * radius
    clamped = max(0, min(100, int(score)))
    offset = round(circumference * (1 - clamped / 100.0), 1)
    return (
        '<div class="ring-wrap"><svg class="ring" viewBox="0 0 120 120" role="img" aria-label="'
        + _esc(label)
        + " "
        + str(clamped)
        + ' out of 100"><circle class="track" cx="60" cy="60" r="'
        + str(radius)
        + '"/><circle class="value" cx="60" cy="60" r="'
        + str(radius)
        + '" style="stroke:'
        + _score_colour(clamped)
        + ";stroke-dasharray:"
        + str(round(circumference, 1))
        + ";stroke-dashoffset:"
        + str(offset)
        + '"/></svg><div class="ring-text">'
        + str(clamped)
        + "</div></div>"
    )


def _stat_list(rows: list[tuple[str, object, str]]) -> str:
    """Coloured dot + label + right-aligned value list used inside score cards."""
    out = ['<ul class="stats">']
    for label, value, dot_class in rows:
        out.append(
            '<li><span class="dot '
            + dot_class
            + '"></span><span class="stat-label">'
            + _esc(label)
            + '</span><span class="stat-value">'
            + _esc(value)
            + "</span></li>"
        )
    out.append("</ul>")
    return "".join(out)


def _tool_hints(annotations: dict) -> str:
    """Truthy annotation hints such as readonly or destructive, in stable order."""
    names = []
    for key in sorted(annotations):
        if annotations[key] is True:
            names.append(str(key).replace("Hint", "").lower())
    return ", ".join(names) if names else "-"


def _verdict(card, audit_report) -> tuple[str, str]:
    """One-sentence release verdict derived from the two scores."""
    counts = card.counts()
    blocking = [f for f in audit_report.findings if f.severity.value in ("critical", "high")]
    reasons = []
    if counts["FAIL"]:
        reasons.append(str(counts["FAIL"]) + " failed check" + ("" if counts["FAIL"] == 1 else "s"))
    if blocking:
        reasons.append(
            str(len(blocking)) + " high or critical finding" + ("" if len(blocking) == 1 else "s")
        )
    if reasons:
        return "bad", "Not ready to ship: " + " and ".join(reasons) + "."
    soft = []
    if counts["WARN"]:
        soft.append(str(counts["WARN"]) + " warning" + ("" if counts["WARN"] == 1 else "s"))
    if audit_report.findings:
        total = len(audit_report.findings)
        soft.append(str(total) + " lower-severity finding" + ("" if total == 1 else "s"))
    if soft:
        return "warn", "Ship with caution: " + " and ".join(soft) + "."
    return "ok", "Clean run: every applicable check passes and no security rule matched."


def _filter_chips(attr: str, options: list[tuple[str, str, int]]) -> str:
    """Clickable filter chips: (value, label, count) with 'all' first."""
    out = []
    for index, (value, label, count) in enumerate(options):
        out.append(
            '<button class="chip-btn'
            + (" is-active" if index == 0 else "")
            + '" type="button" '
            + attr
            + '="'
            + _esc(value)
            + '">'
            + _esc(label)
            + ' <span class="n">'
            + str(count)
            + "</span></button>"
        )
    return "".join(out)


def _html_head(card, manifest, audit_report, transcript) -> list[str]:
    """Top bar, hero with the release verdict, table of contents and score cards."""
    counts = card.counts()
    finding_counts = audit_report.counts()
    verdict_class, verdict_text = _verdict(card, audit_report)
    parts: list[str] = []
    parts.append(
        '<header class="topbar"><div class="brand"><span class="brand-mark">&gt;_</span>'
        '<span class="brand-name">mcp-doctor</span><span class="brand-ver">v'
        + _esc(__version__)
        + '</span></div><div class="actions">'
        '<button class="btn" id="theme-toggle" type="button">Light theme</button>'
        '<button class="btn" type="button" data-print>Print / PDF</button>'
        "</div></header>"
    )
    parts.append('<main class="wrap">')
    parts.append('<section class="hero">')
    parts.append('<div class="eyebrow">MCP SERVER REPORT</div>')
    parts.append("<h1>" + _esc(card.server) + "</h1>")
    parts.append(
        '<p class="sub">protocol <code>'
        + _esc(card.protocol)
        + "</code> &middot; "
        + str(len(card.checks))
        + " conformance checks &middot; "
        + str(audit_report.rules_checked)
        + " security rules</p>"
    )
    parts.append('<div class="verdict ' + verdict_class + '">' + _esc(verdict_text) + "</div>")
    parts.append(
        '<nav class="toc" aria-label="Report sections">'
        '<a href="#overview">Overview</a>'
        '<a href="#checks">Conformance</a>'
        '<a href="#findings">Security</a>'
        '<a href="#surface">Surface</a>'
        + ('<a href="#transcript">Transcript</a>' if transcript else "")
        + "</nav>"
    )
    parts.append("</section>")

    parts.append('<section id="overview" class="cards">')
    parts.append(
        '<article class="card"><div class="card-head"><span class="label">Conformance</span>'
        '<span class="grade '
        + _grade_class(card.score)
        + '">grade '
        + _esc(card.grade())
        + "</span></div>"
        '<div class="score-body">'
        + _ring(card.score, "Conformance score")
        + _stat_list(
            [
                ("pass", counts["PASS"], "green"),
                ("warn", counts["WARN"], "amber"),
                ("fail", counts["FAIL"], "red"),
                ("skip", counts["SKIP"], "grey"),
            ]
        )
        + "</div></article>"
    )
    parts.append(
        '<article class="card"><div class="card-head"><span class="label">Security</span>'
        '<span class="grade '
        + _grade_class(audit_report.score)
        + '">grade '
        + _esc(audit_report.grade())
        + "</span></div>"
        '<div class="score-body">'
        + _ring(audit_report.score, "Security score")
        + _stat_list(
            [
                ("critical", finding_counts["critical"], "purple"),
                ("high", finding_counts["high"], "red"),
                ("medium", finding_counts["medium"], "amber"),
                ("low", finding_counts["low"], "blue"),
                ("info", finding_counts["info"], "grey"),
            ]
        )
        + "</div></article>"
    )
    parts.append(
        '<article class="card"><div class="card-head"><span class="label">Surface</span>'
        '<span class="grade grade-none">'
        + str(len(manifest.tools) + len(manifest.resources) + len(manifest.prompts))
        + ' items</span></div><div class="score-body">'
        + _stat_list(
            [
                ("tools", len(manifest.tools), "accent"),
                ("resources", len(manifest.resources), "accent"),
                ("templates", len(manifest.resource_templates), "accent"),
                ("prompts", len(manifest.prompts), "accent"),
            ]
        )
        + "</div></article>"
    )
    parts.append("</section>")
    return parts


def _html_checks(card) -> list[str]:
    """Conformance section: filterable, searchable check table."""
    counts = card.counts()
    parts: list[str] = []
    parts.append('<section id="checks" class="section">')
    parts.append(
        '<div class="section-head"><h2>Conformance checks</h2><span class="count">'
        + str(len(card.checks))
        + " checks</span></div>"
    )
    parts.append(
        '<div class="toolbar"><div class="filters" role="group" aria-label="Filter checks">'
    )
    parts.append(
        _filter_chips(
            "data-status-filter",
            [
                ("all", "All", len(card.checks)),
                ("FAIL", "Fail", counts["FAIL"]),
                ("WARN", "Warn", counts["WARN"]),
                ("SKIP", "Skip", counts["SKIP"]),
                ("PASS", "Pass", counts["PASS"]),
            ],
        )
    )
    parts.append("</div>")
    parts.append(
        '<input class="search" type="search" placeholder="Search checks by id, name or detail" '
        'aria-label="Search checks">'
    )
    parts.append(
        '<span class="showing" id="checks-visible">'
        + str(len(card.checks))
        + " of "
        + str(len(card.checks))
        + "</span></div>"
    )
    parts.append(
        '<div class="table-wrap"><table><thead><tr><th>ID</th><th>Area</th><th>Check</th>'
        "<th>Status</th><th>Detail</th></tr></thead><tbody>"
    )
    for check in card.checks:
        group = check.id.split("-")[0] if "-" in check.id else check.id
        area = CHECK_AREAS.get(group, group)
        search = " ".join([check.id, area, check.name, check.status, check.detail, check.evidence])
        detail = _esc(check.detail)
        if check.evidence:
            detail += '<div class="evidence mono">' + _esc(check.evidence) + "</div>"
        parts.append(
            '<tr data-status="'
            + _esc(check.status)
            + '" data-search="'
            + _esc(search)
            + '"><td class="mono rule-id">'
            + _esc(check.id)
            + '</td><td><span class="area">'
            + _esc(area)
            + '</span></td><td class="strong">'
            + _esc(check.name)
            + '</td><td><span class="pill '
            + PILL_CLASSES.get(check.status, "skip")
            + '">'
            + _esc(check.status)
            + '</span></td><td class="evidence">'
            + detail
            + "</td></tr>"
        )
    parts.append("</tbody></table></div>")
    parts.append(
        '<p class="no-match" id="checks-empty" hidden>No checks match the current filter.</p>'
    )
    parts.append("</section>")
    return parts


def _html_findings(audit_report) -> list[str]:
    """Security section: severity-filterable findings with evidence, fix and copy."""
    parts: list[str] = []
    parts.append('<section id="findings" class="section">')
    parts.append(
        '<div class="section-head"><h2>Security findings</h2><span class="count">'
        + str(len(audit_report.findings))
        + " finding"
        + ("" if len(audit_report.findings) == 1 else "s")
        + "</span></div>"
    )
    if not audit_report.findings:
        parts.append(
            '<p class="empty">No findings: nothing in the advertised surface matched a rule.</p>'
        )
        parts.append("</section>")
        return parts
    counts = audit_report.counts()
    parts.append(
        '<div class="toolbar"><div class="filters" role="group" aria-label="Filter findings">'
    )
    parts.append(
        _filter_chips(
            "data-severity-filter",
            [
                ("all", "All", len(audit_report.findings)),
                ("critical", "Critical", counts["critical"]),
                ("high", "High", counts["high"]),
                ("medium", "Medium", counts["medium"]),
                ("low", "Low", counts["low"]),
                ("info", "Info", counts["info"]),
            ],
        )
    )
    parts.append("</div>")
    parts.append(
        '<input class="search" type="search" placeholder="Search findings by rule, title or fix" '
        'aria-label="Search findings">'
    )
    parts.append(
        '<span class="showing" id="findings-visible">'
        + str(len(audit_report.findings))
        + " of "
        + str(len(audit_report.findings))
        + "</span></div>"
    )
    parts.append(
        '<div class="table-wrap"><table><thead><tr><th>Rule</th><th>Severity</th><th>Finding</th>'
        "<th>Evidence</th><th>Fix</th><th></th></tr></thead><tbody>"
    )
    for finding in audit_report.findings:
        severity = finding.severity.value
        search = " ".join(
            [finding.rule, severity, finding.title, finding.where, finding.evidence, finding.fix]
        )
        copy_text = (
            finding.rule
            + " ("
            + severity.upper()
            + "): "
            + finding.title
            + "\n  where: "
            + finding.where
            + "\n  evidence: "
            + finding.evidence
            + "\n  fix: "
            + finding.fix
        )
        parts.append(
            '<tr data-severity="'
            + _esc(severity)
            + '" data-search="'
            + _esc(search)
            + '"><td class="mono rule-id">'
            + _esc(finding.rule)
            + '</td><td><span class="pill '
            + _esc(severity)
            + '">'
            + _esc(severity.upper())
            + '</span></td><td class="strong">'
            + _esc(finding.title)
            + '<div class="evidence">'
            + _esc(finding.where)
            + '</div></td><td class="evidence mono">'
            + _esc(finding.evidence)
            + '</td><td class="fix">'
            + _esc(finding.fix)
            + '</td><td><button class="copy-btn" type="button" data-copy="'
            + _esc(copy_text)
            + '" aria-label="Copy this finding as text">Copy</button></td></tr>'
        )
    parts.append("</tbody></table></div>")
    parts.append(
        '<p class="no-match" id="findings-empty" hidden>No findings match the current filter.</p>'
    )
    parts.append("</section>")
    return parts


def _html_surface(manifest) -> list[str]:
    """Advertised surface: tools, resources, templates, prompts and warnings."""
    parts: list[str] = []
    parts.append('<section id="surface" class="section">')
    parts.append('<div class="section-head"><h2>Advertised surface</h2></div>')
    if manifest.warnings:
        parts.append('<div class="warn-box"><strong>Warnings</strong><ul>')
        for warning in manifest.warnings:
            parts.append("<li>" + _esc(warning) + "</li>")
        parts.append("</ul></div>")

    parts.append("<h3>Tools &middot; " + str(len(manifest.tools)) + "</h3>")
    if manifest.tools:
        parts.append(
            '<div class="table-wrap"><table><thead><tr><th>Tool</th><th>Signature</th>'
            "<th>Hints</th><th>Description</th></tr></thead><tbody>"
        )
        for tool in manifest.tools:
            parts.append(
                '<tr><td class="mono strong">'
                + _esc(tool.name)
                + '</td><td class="mono evidence">'
                + _esc(tool.signature())
                + '</td><td class="evidence">'
                + _esc(_tool_hints(tool.annotations))
                + "</td><td>"
                + _esc(tool.description)
                + "</td></tr>"
            )
        parts.append("</tbody></table></div>")
    else:
        parts.append('<p class="empty">No tools advertised.</p>')

    if manifest.resources:
        parts.append("<h3>Resources &middot; " + str(len(manifest.resources)) + "</h3>")
        parts.append(
            '<div class="table-wrap"><table><thead><tr><th>URI</th><th>Name</th><th>MIME</th>'
            "<th>Description</th></tr></thead><tbody>"
        )
        for item in manifest.resources:
            parts.append(
                '<tr><td class="mono evidence">'
                + _esc(item.uri)
                + '</td><td class="strong">'
                + _esc(item.name)
                + '</td><td class="mono evidence">'
                + _esc(item.mime_type or "-")
                + '</td><td class="evidence">'
                + _esc(item.description or "-")
                + "</td></tr>"
            )
        parts.append("</tbody></table></div>")

    if manifest.resource_templates:
        parts.append(
            "<h3>Resource templates &middot; " + str(len(manifest.resource_templates)) + "</h3>"
        )
        parts.append(
            '<div class="table-wrap"><table><thead><tr><th>URI template</th><th>Name</th>'
            "<th>MIME</th></tr></thead><tbody>"
        )
        for item in manifest.resource_templates:
            parts.append(
                '<tr><td class="mono evidence">'
                + _esc(item.uri_template)
                + '</td><td class="strong">'
                + _esc(item.name)
                + '</td><td class="mono evidence">'
                + _esc(item.mime_type or "-")
                + "</td></tr>"
            )
        parts.append("</tbody></table></div>")

    if manifest.prompts:
        parts.append("<h3>Prompts &middot; " + str(len(manifest.prompts)) + "</h3>")
        parts.append(
            '<div class="table-wrap"><table><thead><tr><th>Prompt</th><th>Arguments</th>'
            "<th>Description</th></tr></thead><tbody>"
        )
        for prompt in manifest.prompts:
            arguments = ", ".join(str(a.get("name")) for a in prompt.arguments) or "-"
            parts.append(
                '<tr><td class="mono strong">'
                + _esc(prompt.name)
                + '</td><td class="mono evidence">'
                + _esc(arguments)
                + "</td><td>"
                + _esc(prompt.description or "-")
                + "</td></tr>"
            )
        parts.append("</tbody></table></div>")

    parts.append("</section>")
    return parts


def render_html(card, audit_report, manifest, transcript: list[str] | None = None) -> str:
    """Build a single self-contained interactive HTML report: no CDN, no external assets.

    The page carries its own CSS and a small vanilla script (theme toggle, status
    and severity filters with search, copy buttons, print), so it renders the same
    from a local file, an air-gapped CI artefact or an email attachment.
    """
    parts: list[str] = []
    parts.append('<!doctype html><html lang="en" data-theme="dark"><head><meta charset="utf-8">')
    parts.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
    parts.append("<title>mcp-doctor report - " + _esc(card.server) + "</title>")
    parts.append("<style>" + CSS + "</style></head><body>")
    parts.extend(_html_head(card, manifest, audit_report, transcript))
    parts.extend(_html_checks(card))
    parts.extend(_html_findings(audit_report))
    parts.extend(_html_surface(manifest))

    if transcript:
        parts.append('<section id="transcript" class="section">')
        parts.append(
            '<div class="section-head"><h2>Protocol transcript</h2><span class="count">'
            + str(len(transcript))
            + " exchanges</span></div>"
        )
        parts.append(
            '<div class="table-wrap"><table><thead><tr><th>#</th><th>Exchange</th>'
            "</tr></thead><tbody>"
        )
        for index, line in enumerate(transcript, 1):
            parts.append(
                '<tr><td class="mono rule-id">'
                + str(index).rjust(2, "0")
                + '</td><td class="mono evidence">'
                + _esc(line)
                + "</td></tr>"
            )
        parts.append("</tbody></table></div>")
        parts.append("</section>")

    parts.append(
        "<footer><span>Generated by mcp-doctor "
        + _esc(__version__)
        + " &middot; no external assets &middot; no network calls beyond the server under test"
        + "</span><span>single file, open offline</span></footer>"
    )
    parts.append("</main>")
    parts.append("<script>" + SCRIPT + "</script>")
    parts.append("</body></html>")
    return "".join(parts)
