# Changelog

All notable changes to mcp-doctor are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2026-12-23

### Added

- `diff OLD NEW` command: compares a committed manifest against a fresh one,
  classifies every difference added / removed / changed, marks the breaking
  ones (removed tool, new required argument, changed argument type, removed
  outputSchema, removed capability, removed resource or prompt) and exits 1
  when any exists. `--fail-on breaking|any|none`, `--format text|json|md`.
  `examples/baselines/demo-tools-0.9.0.json` is a real earlier manifest used
  by the docs and the test suite.
- Interactive HTML report: light/dark theme toggle, status and severity filter
  chips with live counts, text search over checks and findings, one-click copy
  of a finding with evidence and fix, print stylesheet, release verdict banner,
  SVG score rings, area column, and resources / templates / prompts tables.
- `FORCE_COLOR` support for terminal colour when stdout is not a TTY.
- Letter grades in the terminal scorecards are coloured by outcome.

### Changed

- HTML rendering moved to `mcp_doctor.htmlreport`; `report.render_html` stays
  the public import. The report footer and header carry the real version.
- `inspect --html` and `report` now include check evidence under each check.

## [1.0.0] - 2026-11-23

### Added

- JSON-RPC 2.0 client with newline-delimited stdio framing and Streamable
  HTTP/SSE transports, both implemented on the standard library.
- 25-check protocol conformance suite with a weighted 0-100 score, letter
  grade, JSON/Markdown output and a --fail-under gate.
- 13 static security rules (MCP201-MCP213) covering shell-injection surface,
  credential leaks, path traversal, filesystem-root resources, unbounded
  execution strings, prompt-injection phrasing, capability mismatch,
  over-broad tools, missing annotations and tool-name hygiene.
- test-tool command that validates arguments against inputSchema, performs a
  real tools/call, and validates structuredContent against outputSchema.
- inspect with Markdown reference documentation, deterministic manifest
  export and a self-contained HTML report.
- discover for scanning MCP client configuration files for broken and dead
  entries.
- init for generating a runnable demo stdio server.
- Zero-dependency JSON Schema validator covering the keyword subset MCP
  servers actually use, with schema-document sanity checks.
- Benchmark harness (benchmarks/run.py) that produces docs/BENCHMARKS.md and
  benchmarks/results.json.
- Demo server and deliberately insecure server under examples/, both runnable
  offline and used by the test suite.

### Known limitations

- The Streamable HTTP transport does not follow a separate GET stream; only
  the POST response body is consumed.
- No OAuth support for protected remote endpoints.
- The JSON Schema validator implements a documented subset of draft 2020-12.
