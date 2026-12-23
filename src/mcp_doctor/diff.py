"""Baseline diffing: compare two manifests and classify what changed.

`inspect --manifest` writes a deterministic manifest with no timestamps, so a
committed manifest can serve as a lock file. `diff` compares that baseline
against a fresh manifest, labels every difference added / removed / changed,
and marks the ones that break existing callers: a removed tool, a new required
argument, a narrowed argument type, a dropped capability. That turns the
manifest into a regression gate without needing a server during review.

The comparison works on the manifest document as written, not on live objects,
so it runs offline and against manifests produced by older versions of
mcp-doctor as long as the fields it reads are present.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .errors import UsageError
from .report import GREEN, GREY, RED, YELLOW, Style, table, truncate

SCOPE_ORDER = {
    "server": 0,
    "capabilities": 1,
    "tools": 2,
    "resources": 3,
    "resourceTemplates": 4,
    "prompts": 5,
    "instructions": 6,
}
KIND_COLOURS = {"added": GREEN, "removed": RED, "changed": YELLOW}


@dataclass
class Change:
    """One difference between two manifests."""

    scope: str
    name: str
    kind: str
    breaking: bool
    summary: str
    detail: str = ""

    def to_dict(self) -> dict:
        """JSON-ready form."""
        return {
            "scope": self.scope,
            "name": self.name,
            "kind": self.kind,
            "breaking": self.breaking,
            "summary": self.summary,
            "detail": self.detail,
        }


@dataclass
class ManifestDiff:
    """The full set of differences plus the two labels they were read from."""

    old_label: str
    new_label: str
    changes: list[Change] = field(default_factory=list)

    @property
    def breaking(self) -> list[Change]:
        """Changes that break a client written against the baseline."""
        return [change for change in self.changes if change.breaking]

    def counts(self) -> dict[str, int]:
        """Changes per kind, plus the breaking subtotal."""
        out = {"added": 0, "removed": 0, "changed": 0, "breaking": 0}
        for change in self.changes:
            out[change.kind] = out.get(change.kind, 0) + 1
            if change.breaking:
                out["breaking"] += 1
        return out

    def to_dict(self) -> dict:
        """JSON-ready form used by --format json."""
        return {
            "baseline": self.old_label,
            "manifest": self.new_label,
            "counts": self.counts(),
            "breaking": len(self.breaking),
            "changes": [change.to_dict() for change in self.changes],
        }


def load_manifest(path_text: str, role: str = "manifest") -> dict:
    """Read a manifest written by `inspect --manifest` and check its shape.

    Every failure is a UsageError with the next step spelled out, because a
    wrong path or a half-written file is a user error rather than a finding.
    """
    path = Path(path_text)
    if not path.is_file():
        raise UsageError(
            "no such " + role + " file: " + path_text + "\n"
            'hint: write one with: python -m mcp_doctor inspect --stdio "<command>" --manifest '
            + path_text
        )
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise UsageError("cannot read " + role + " " + path_text + ": " + str(exc)) from exc
    try:
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        raise UsageError(
            role + " " + path_text + " is not valid JSON: " + str(exc) + "\n"
            "hint: re-create it with inspect --manifest"
        ) from exc
    if not isinstance(document, dict) or not isinstance(document.get("server"), dict):
        raise UsageError(
            role + " " + path_text + " is not a manifest written by inspect --manifest "
            '(expected a JSON object with a "server" block and a "tools" list)'
        )
    if not isinstance(document.get("tools"), list):
        raise UsageError(
            role + " " + path_text + ' has no "tools" list; re-create it with inspect --manifest'
        )
    return document


def _strings(value: object) -> list[str]:
    """Coerce a JSON value that should be a list of names into one."""
    if isinstance(value, list):
        return [str(item) for item in value]
    return []


def _type_label(schema: object) -> str:
    """Compact type label for an argument schema, matching Tool.signature()."""
    if not isinstance(schema, dict):
        return "any"
    kind = schema.get("type")
    if isinstance(kind, list):
        return "|".join(str(item) for item in kind)
    if isinstance(kind, str):
        return kind
    if "enum" in schema:
        return "enum"
    return "any"


def _diff_server(old: dict, new: dict) -> list[Change]:
    changes: list[Change] = []
    before = old.get("server") if isinstance(old.get("server"), dict) else {}
    after = new.get("server") if isinstance(new.get("server"), dict) else {}
    for field_name, label, breaking in (
        ("name", "server name", True),
        ("version", "server version", False),
        ("protocolVersion", "protocol version", True),
    ):
        old_value = before.get(field_name)
        new_value = after.get(field_name)
        if old_value != new_value:
            changes.append(
                Change(
                    "server",
                    str(after.get("name") or before.get("name") or "server"),
                    "changed",
                    breaking,
                    label + " changed from " + str(old_value) + " to " + str(new_value),
                )
            )
    return changes


def _diff_capabilities(old: dict, new: dict) -> list[Change]:
    changes: list[Change] = []
    before = old.get("capabilities") if isinstance(old.get("capabilities"), dict) else {}
    after = new.get("capabilities") if isinstance(new.get("capabilities"), dict) else {}
    for name in sorted(set(after) - set(before)):
        changes.append(Change("capabilities", name, "added", False, "capability was added"))
    for name in sorted(set(before) - set(after)):
        changes.append(Change("capabilities", name, "removed", True, "capability was removed"))
    for name in sorted(set(before) & set(after)):
        if before[name] != after[name]:
            changes.append(
                Change(
                    "capabilities",
                    name,
                    "changed",
                    False,
                    "capability options changed from "
                    + json.dumps(before[name], sort_keys=True)
                    + " to "
                    + json.dumps(after[name], sort_keys=True),
                )
            )
    return changes


def _diff_tool(old: dict, new: dict) -> list[Change]:
    changes: list[Change] = []
    name = str(new.get("name") or old.get("name") or "tool")
    old_schema = old.get("inputSchema") if isinstance(old.get("inputSchema"), dict) else {}
    new_schema = new.get("inputSchema") if isinstance(new.get("inputSchema"), dict) else {}
    old_props = old_schema.get("properties")
    old_props = old_props if isinstance(old_props, dict) else {}
    new_props = new_schema.get("properties")
    new_props = new_props if isinstance(new_props, dict) else {}
    old_required = set(_strings(old_schema.get("required")))
    new_required = set(_strings(new_schema.get("required")))

    for argument in sorted(new_required - old_required):
        if argument in old_props:
            summary = "argument '" + argument + "' became required"
        else:
            summary = "new required argument '" + argument + "' was added"
        changes.append(Change("tools", name, "changed", True, summary))
    for argument in sorted(old_required - new_required):
        changes.append(
            Change(
                "tools",
                name,
                "changed",
                False,
                "argument '" + argument + "' is no longer required",
            )
        )
    for argument in sorted(set(new_props) - set(old_props)):
        if argument in new_required:
            continue
        changes.append(
            Change(
                "tools", name, "changed", False, "optional argument '" + argument + "' was added"
            )
        )
    for argument in sorted(set(old_props) - set(new_props)):
        changes.append(
            Change("tools", name, "changed", True, "argument '" + argument + "' was removed")
        )
    for argument in sorted(set(old_props) & set(new_props)):
        before_type = _type_label(old_props[argument])
        after_type = _type_label(new_props[argument])
        if before_type != after_type:
            changes.append(
                Change(
                    "tools",
                    name,
                    "changed",
                    True,
                    "argument '"
                    + argument
                    + "' changed type from "
                    + before_type
                    + " to "
                    + after_type,
                )
            )

    if str(old.get("description") or "") != str(new.get("description") or ""):
        changes.append(Change("tools", name, "changed", False, "description changed"))
    old_output = old.get("outputSchema")
    new_output = new.get("outputSchema")
    if old_output != new_output:
        if old_output and not new_output:
            changes.append(Change("tools", name, "changed", True, "outputSchema was removed"))
        elif new_output and not old_output:
            changes.append(Change("tools", name, "changed", False, "outputSchema was added"))
        else:
            changes.append(Change("tools", name, "changed", True, "outputSchema changed"))
    old_annotations = old.get("annotations") if isinstance(old.get("annotations"), dict) else {}
    new_annotations = new.get("annotations") if isinstance(new.get("annotations"), dict) else {}
    if old_annotations != new_annotations:
        changes.append(Change("tools", name, "changed", False, "annotations changed"))
    return changes


def _diff_prompt(old: dict, new: dict) -> list[Change]:
    changes: list[Change] = []
    name = str(new.get("name") or old.get("name") or "prompt")
    old_arguments = [a for a in old.get("arguments", []) if isinstance(a, dict)]
    new_arguments = [a for a in new.get("arguments", []) if isinstance(a, dict)]
    old_names = {str(a.get("name")) for a in old_arguments}
    new_names = {str(a.get("name")) for a in new_arguments}
    old_required = {str(a.get("name")) for a in old_arguments if a.get("required") is True}
    new_required = {str(a.get("name")) for a in new_arguments if a.get("required") is True}
    for argument in sorted(new_names - old_names):
        state = "required" if argument in new_required else "optional"
        changes.append(
            Change(
                "prompts",
                name,
                "changed",
                False,
                "argument '" + argument + "' (" + state + ") was added",
            )
        )
    for argument in sorted(old_names - new_names):
        changes.append(
            Change("prompts", name, "changed", True, "argument '" + argument + "' was removed")
        )
    for argument in sorted(new_required - old_required):
        changes.append(
            Change("prompts", name, "changed", True, "argument '" + argument + "' became required")
        )
    if str(old.get("description") or "") != str(new.get("description") or ""):
        changes.append(Change("prompts", name, "changed", False, "description changed"))
    return changes


def _index(items: object, key: str) -> dict[str, dict]:
    """Index a manifest list by a string key, skipping malformed entries."""
    out: dict[str, dict] = {}
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and item.get(key) is not None:
                out[str(item.get(key))] = item
    return out


def _diff_named(
    scope: str, noun: str, before: dict[str, dict], after: dict[str, dict], compare=None
) -> list[Change]:
    """Generic added / removed / changed diff for resources, templates and prompts."""
    changes: list[Change] = []
    for name in sorted(set(after) - set(before)):
        changes.append(Change(scope, name, "added", False, noun + " '" + name + "' was added"))
    for name in sorted(set(before) - set(after)):
        changes.append(Change(scope, name, "removed", True, noun + " '" + name + "' was removed"))
    for name in sorted(set(before) & set(after)):
        if compare is not None:
            changes.extend(compare(before[name], after[name]))
        elif before[name] != after[name]:
            changes.append(Change(scope, name, "changed", False, "definition changed"))
    return changes


def _diff_resource(old: dict, new: dict) -> list[Change]:
    changes: list[Change] = []
    name = str(new.get("uri") or old.get("uri") or "resource")
    if str(old.get("name") or "") != str(new.get("name") or ""):
        changes.append(Change("resources", name, "changed", False, "name changed"))
    if str(old.get("mimeType") or "") != str(new.get("mimeType") or ""):
        changes.append(
            Change(
                "resources",
                name,
                "changed",
                False,
                "mimeType changed from "
                + (str(old.get("mimeType")) or "none")
                + " to "
                + (str(new.get("mimeType")) or "none"),
            )
        )
    if str(old.get("description") or "") != str(new.get("description") or ""):
        changes.append(Change("resources", name, "changed", False, "description changed"))
    return changes


def _diff_template(old: dict, new: dict) -> list[Change]:
    changes: list[Change] = []
    name = str(new.get("uriTemplate") or old.get("uriTemplate") or "template")
    if str(old.get("name") or "") != str(new.get("name") or ""):
        changes.append(Change("resourceTemplates", name, "changed", False, "name changed"))
    if str(old.get("mimeType") or "") != str(new.get("mimeType") or ""):
        changes.append(Change("resourceTemplates", name, "changed", False, "mimeType changed"))
    return changes


def diff_manifests(old: dict, new: dict, old_label: str, new_label: str) -> ManifestDiff:
    """Compare two manifest documents and return the classified differences."""
    changes: list[Change] = []
    changes.extend(_diff_server(old, new))
    changes.extend(_diff_capabilities(old, new))
    changes.extend(
        _diff_named(
            "tools",
            "tool",
            _index(old.get("tools"), "name"),
            _index(new.get("tools"), "name"),
            _diff_tool,
        )
    )
    changes.extend(
        _diff_named(
            "resources",
            "resource",
            _index(old.get("resources"), "uri"),
            _index(new.get("resources"), "uri"),
            _diff_resource,
        )
    )
    changes.extend(
        _diff_named(
            "resourceTemplates",
            "resource template",
            _index(old.get("resourceTemplates"), "uriTemplate"),
            _index(new.get("resourceTemplates"), "uriTemplate"),
            _diff_template,
        )
    )
    changes.extend(
        _diff_named(
            "prompts",
            "prompt",
            _index(old.get("prompts"), "name"),
            _index(new.get("prompts"), "name"),
            _diff_prompt,
        )
    )
    if str(old.get("instructions") or "") != str(new.get("instructions") or ""):
        changes.append(
            Change("instructions", "instructions", "changed", False, "instructions changed")
        )
    changes.sort(key=lambda c: (SCOPE_ORDER.get(c.scope, 99), c.name, c.summary))
    return ManifestDiff(old_label=old_label, new_label=new_label, changes=changes)


def render_diff(diff: ManifestDiff, style: Style, verbose: bool = False) -> str:
    """Render a ManifestDiff for the terminal."""
    counts = diff.counts()
    lines: list[str] = [style.bold("manifest diff")]
    lines.append(style.paint("baseline  " + diff.old_label, GREY))
    lines.append(style.paint("manifest  " + diff.new_label, GREY))
    lines.append("")
    if not diff.changes:
        lines.append(
            style.paint("  no changes: the two manifests describe the same server surface", GREEN)
        )
        return "\n".join(lines)
    if counts["breaking"]:
        verdict = style.paint(str(counts["breaking"]) + " breaking", RED)
    else:
        verdict = style.paint("no breaking changes", GREEN)
    lines.append(
        verdict
        + "   "
        + style.paint(str(counts["added"]) + " added", GREEN)
        + "  "
        + style.paint(str(counts["removed"]) + " removed", RED)
        + "  "
        + style.paint(str(counts["changed"]) + " changed", YELLOW)
    )
    lines.append("")
    rows = []
    for change in diff.changes:
        kind = style.paint(change.kind.ljust(7), KIND_COLOURS.get(change.kind, GREY))
        impact = style.paint("BREAKING", RED) if change.breaking else style.paint("-", GREY)
        rows.append([change.scope, truncate(change.name, 30), kind, impact, change.summary])
    lines.append(table(["SCOPE", "NAME", "KIND", "IMPACT", "SUMMARY"], rows, style))
    if verbose:
        details = [change for change in diff.changes if change.detail]
        if details:
            lines.append("")
            for change in details:
                lines.append(
                    style.paint(
                        "  " + change.scope + " " + change.name + ": " + change.detail, GREY
                    )
                )
    return "\n".join(lines)


def render_diff_markdown(diff: ManifestDiff) -> str:
    """Render a ManifestDiff as a Markdown comment for a pull request."""
    counts = diff.counts()
    lines = ["# Manifest diff", ""]
    lines.append(
        "Baseline `" + diff.old_label + "` against fresh manifest `" + diff.new_label + "`."
    )
    lines.append("")
    if not diff.changes:
        lines.append("No changes: the two manifests describe the same server surface.")
        return "\n".join(lines) + "\n"
    lines.append(
        "**"
        + str(counts["breaking"])
        + " breaking change"
        + ("" if counts["breaking"] == 1 else "s")
        + "** across "
        + str(len(diff.changes))
        + " change"
        + ("" if len(diff.changes) == 1 else "s")
        + ": "
        + str(counts["added"])
        + " added, "
        + str(counts["removed"])
        + " removed, "
        + str(counts["changed"])
        + " changed."
    )
    lines.append("")
    lines.append("| Scope | Name | Kind | Impact | Change |")
    lines.append("| --- | --- | --- | --- | --- |")
    for change in diff.changes:
        lines.append(
            "| "
            + change.scope
            + " | "
            + change.name.replace("|", "/")
            + " | "
            + change.kind
            + " | "
            + ("BREAKING" if change.breaking else "-")
            + " | "
            + change.summary.replace("|", "/")
            + " |"
        )
    return "\n".join(lines) + "\n"
