"""Baseline diffing: classification, exit codes, rendering and bad inputs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mcp_doctor.cli import main
from mcp_doctor.diff import (
    diff_manifests,
    load_manifest,
    render_diff,
    render_diff_markdown,
)
from mcp_doctor.errors import UsageError
from mcp_doctor.report import Style

PLAIN = Style(colour=False)
ROOT = Path(__file__).resolve().parents[1]


def run(argv):
    try:
        return main(argv)
    except SystemExit as exc:
        return int(exc.code or 0)


def manifest(**overrides):
    """A small valid manifest document with overridable sections."""
    document = {
        "manifestVersion": "1",
        "server": {"name": "demo", "version": "1.0.0", "protocolVersion": "2025-06-18"},
        "capabilities": {"tools": {}},
        "instructions": None,
        "tools": [],
        "resources": [],
        "resourceTemplates": [],
        "prompts": [],
    }
    document.update(overrides)
    return document


def tool(
    name, properties=None, required=None, description="", output_schema=None, annotations=None
):
    """Build one tool entry in manifest shape."""
    if properties is None:
        properties = {"text": {"type": "string"}}
    return {
        "name": name,
        "description": description,
        "signature": name,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": list(required or []),
        },
        "outputSchema": output_schema,
        "annotations": annotations or {},
    }


def summaries(result):
    return [change.summary for change in result.changes]


def write(path: Path, document: dict) -> str:
    path.write_text(json.dumps(document, indent=2), encoding="utf-8")
    return str(path)


def test_identical_manifests_have_no_changes():
    document = manifest(tools=[tool("add", {"a": {"type": "integer"}}, ["a"])])
    result = diff_manifests(document, document, "old.json", "new.json")
    assert result.changes == []
    assert result.counts() == {"added": 0, "removed": 0, "changed": 0, "breaking": 0}
    text = render_diff(result, PLAIN)
    assert "no changes" in text


def test_added_tool_is_breaking_free():
    old = manifest(tools=[tool("add")])
    new = manifest(tools=[tool("add"), tool("count")])
    result = diff_manifests(old, new, "old", "new")
    assert [(c.kind, c.breaking, c.name) for c in result.changes] == [("added", False, "count")]
    assert result.breaking == []


def test_removed_tool_is_breaking():
    old = manifest(tools=[tool("add"), tool("count")])
    new = manifest(tools=[tool("add")])
    result = diff_manifests(old, new, "old", "new")
    assert len(result.breaking) == 1
    assert result.breaking[0].kind == "removed"
    assert result.breaking[0].name == "count"


def test_new_required_argument_is_breaking():
    old = manifest(tools=[tool("add", {"a": {"type": "integer"}}, ["a"])])
    new = manifest(
        tools=[tool("add", {"a": {"type": "integer"}, "b": {"type": "integer"}}, ["a", "b"])]
    )
    result = diff_manifests(old, new, "old", "new")
    assert result.breaking
    assert "new required argument 'b' was added" in summaries(result)


def test_argument_becoming_required_is_breaking():
    old = manifest(tools=[tool("echo", {"text": {"type": "string"}}, [])])
    new = manifest(tools=[tool("echo", {"text": {"type": "string"}}, ["text"])])
    result = diff_manifests(old, new, "old", "new")
    assert [c.summary for c in result.breaking] == ["argument 'text' became required"]


def test_argument_becoming_optional_is_not_breaking():
    old = manifest(tools=[tool("echo", {"text": {"type": "string"}}, ["text"])])
    new = manifest(tools=[tool("echo", {"text": {"type": "string"}}, [])])
    result = diff_manifests(old, new, "old", "new")
    assert result.breaking == []
    assert "argument 'text' is no longer required" in summaries(result)


def test_optional_argument_added_and_removed():
    old = manifest(tools=[tool("echo", {"text": {"type": "string"}}, ["text"])])
    new = manifest(
        tools=[tool("echo", {"text": {"type": "string"}, "loud": {"type": "boolean"}}, ["text"])]
    )
    added = diff_manifests(old, new, "old", "new")
    assert added.breaking == []
    assert "optional argument 'loud' was added" in summaries(added)

    removed = diff_manifests(new, old, "new", "old")
    assert [c.summary for c in removed.breaking] == ["argument 'loud' was removed"]


def test_argument_type_change_is_breaking():
    old = manifest(tools=[tool("add", {"a": {"type": "integer"}}, ["a"])])
    new = manifest(tools=[tool("add", {"a": {"type": "string"}}, ["a"])])
    result = diff_manifests(old, new, "old", "new")
    assert [c.summary for c in result.breaking] == [
        "argument 'a' changed type from integer to string"
    ]


def test_union_type_change_is_breaking():
    old = manifest(tools=[tool("find", {"q": {"type": ["string", "null"]}}, ["q"])])
    new = manifest(tools=[tool("find", {"q": {"type": "string"}}, ["q"])])
    result = diff_manifests(old, new, "old", "new")
    assert "argument 'q' changed type from string|null to string" in summaries(result)


def test_output_schema_added_removed_changed():
    plain = manifest(tools=[tool("add")])
    with_schema = manifest(
        tools=[tool("add", output_schema={"type": "object", "properties": {"sum": {}}})]
    )
    other_schema = manifest(
        tools=[tool("add", output_schema={"type": "object", "properties": {"total": {}}})]
    )
    assert diff_manifests(plain, with_schema, "a", "b").breaking == []
    assert "outputSchema was added" in summaries(diff_manifests(plain, with_schema, "a", "b"))
    assert [c.summary for c in diff_manifests(with_schema, plain, "a", "b").breaking] == [
        "outputSchema was removed"
    ]
    assert [c.summary for c in diff_manifests(with_schema, other_schema, "a", "b").breaking] == [
        "outputSchema changed"
    ]


def test_description_and_annotation_changes_are_not_breaking():
    old = manifest(tools=[tool("add", description="Add two numbers.")])
    new = manifest(
        tools=[tool("add", description="Add two integers.", annotations={"readOnlyHint": True})]
    )
    result = diff_manifests(old, new, "old", "new")
    assert result.breaking == []
    assert "description changed" in summaries(result)
    assert "annotations changed" in summaries(result)


def test_capabilities_added_and_removed():
    old = manifest(capabilities={"tools": {}, "resources": {}})
    new = manifest(capabilities={"tools": {}, "prompts": {}})
    result = diff_manifests(old, new, "old", "new")
    kinds = {(c.scope, c.name, c.kind, c.breaking) for c in result.changes}
    assert ("capabilities", "prompts", "added", False) in kinds
    assert ("capabilities", "resources", "removed", True) in kinds


def test_server_fields_and_instructions():
    old = manifest(
        server={"name": "demo", "version": "1.0.0", "protocolVersion": "2025-06-18"},
        instructions="old text",
    )
    new = manifest(
        server={"name": "demo2", "version": "1.1.0", "protocolVersion": "2025-03-26"},
        instructions="new text",
    )
    result = diff_manifests(old, new, "old", "new")
    breaking = {c.summary for c in result.breaking}
    assert "server name changed from demo to demo2" in breaking
    assert "protocol version changed from 2025-06-18 to 2025-03-26" in breaking
    assert "server version changed from 1.0.0 to 1.1.0" in summaries(result)
    assert "instructions changed" in summaries(result)


def resource(uri, name="Doc", mime="text/markdown"):
    return {"uri": uri, "name": name, "description": "", "mimeType": mime, "size": None}


def test_resource_and_template_changes():
    old = manifest(
        resources=[resource("memo://a"), resource("memo://b")],
        resourceTemplates=[
            {"uriTemplate": "memo://{id}", "name": "Memo", "mimeType": "text/plain"}
        ],
    )
    new = manifest(
        resources=[resource("memo://a", name="Doc 2", mime="text/plain")],
        resourceTemplates=[
            {"uriTemplate": "memo://{id}", "name": "Memo", "mimeType": "text/markdown"}
        ],
    )
    result = diff_manifests(old, new, "old", "new")
    breaking = {(c.scope, c.name) for c in result.breaking}
    assert breaking == {("resources", "memo://b")}
    plain = {(c.scope, c.name, c.summary) for c in result.changes if not c.breaking}
    assert ("resources", "memo://a", "name changed") in plain
    assert ("resources", "memo://a", "mimeType changed from text/markdown to text/plain") in plain
    assert ("resourceTemplates", "memo://{id}", "mimeType changed") in plain


def prompt(name, arguments=None):
    return {"name": name, "description": "", "arguments": arguments or []}


def test_prompt_changes():
    old = manifest(prompts=[prompt("review", [{"name": "code"}]), prompt("old")])
    new = manifest(
        prompts=[prompt("review", [{"name": "code", "required": True}, {"name": "tone"}])]
    )
    result = diff_manifests(old, new, "old", "new")
    breaking = {c.summary for c in result.breaking}
    assert "prompt 'old' was removed" in breaking
    assert "argument 'code' became required" in breaking
    plain = {c.summary for c in result.changes if not c.breaking}
    assert "argument 'tone' (optional) was added" in plain


def test_changes_are_sorted_by_scope_then_name():
    old = manifest(tools=[tool("zeta"), tool("alpha")])
    new = manifest(
        tools=[tool("beta")],
        resources=[resource("memo://x")],
        capabilities={"tools": {}, "prompts": {}},
    )
    result = diff_manifests(old, new, "old", "new")
    scopes = [c.scope for c in result.changes]
    assert scopes == sorted(scopes, key=["capabilities", "tools", "resources"].index)
    tool_changes = [c.name for c in result.changes if c.scope == "tools"]
    assert tool_changes == sorted(tool_changes)


def test_render_diff_contains_table_and_verdict():
    old = manifest(tools=[tool("add")])
    new = manifest(tools=[tool("add", {"text": {"type": "string"}}, ["text"])])
    text = render_diff(diff_manifests(old, new, "old.json", "new.json"), PLAIN)
    assert "manifest diff" in text
    assert "baseline  old.json" in text
    assert "manifest  new.json" in text
    assert "SCOPE" in text and "IMPACT" in text
    assert "BREAKING" in text
    assert "1 breaking" in text


def test_render_diff_without_breaking_says_so():
    old = manifest(tools=[tool("add")])
    new = manifest(tools=[tool("add"), tool("count")])
    text = render_diff(diff_manifests(old, new, "old", "new"), PLAIN)
    assert "no breaking changes" in text


def test_render_diff_markdown_table():
    old = manifest(tools=[tool("add")])
    new = manifest(tools=[tool("add")], capabilities={"tools": {}, "prompts": {}})
    markdown = render_diff_markdown(diff_manifests(old, new, "old.json", "new.json"))
    assert markdown.startswith("# Manifest diff")
    assert "| Scope | Name | Kind | Impact | Change |" in markdown
    assert "**0 breaking changes** across 1 change: 1 added, 0 removed, 0 changed." in markdown
    identical = render_diff_markdown(diff_manifests(old, old, "a", "b"))
    assert "No changes" in identical


def test_unicode_names_survive_and_pipes_are_escaped():
    old = manifest(tools=[tool("add")])
    new = manifest(tools=[tool("汉字工具 🚀", {}, [])])
    result = diff_manifests(old, new, "旧.json", "新.json")
    assert any(c.name == "汉字工具 🚀" for c in result.changes)
    text = render_diff(result, PLAIN)
    assert "汉字工具 🚀" in text
    markdown = render_diff_markdown(result)
    assert "汉字工具 🚀" in markdown
    for line in markdown.splitlines():
        if line.startswith("| ") and "汉字工具" in line:
            assert line.count("|") == 6


def test_to_dict_is_json_ready():
    old = manifest(tools=[tool("add")])
    new = manifest(tools=[tool("count")])
    payload = json.loads(json.dumps(diff_manifests(old, new, "a", "b").to_dict()))
    assert payload["baseline"] == "a"
    assert payload["breaking"] == 1
    assert payload["counts"]["added"] == 1
    assert {(change["name"], change["kind"]) for change in payload["changes"]} == {
        ("add", "removed"),
        ("count", "added"),
    }


def test_large_manifest_diff_is_fast_and_complete():
    old = manifest(tools=[tool("tool_" + str(i)) for i in range(400)])
    new = manifest(
        tools=[tool("tool_" + str(i)) for i in range(1, 400)] + [tool("tool_400"), tool("tool_401")]
    )
    result = diff_manifests(old, new, "old", "new")
    kinds = sorted(change.kind for change in result.changes)
    assert kinds == ["added", "added", "removed"]
    assert [change.name for change in result.breaking] == ["tool_0"]


def test_load_manifest_rejects_missing_and_malformed_files(tmp_path):
    missing = tmp_path / "nope.json"
    with pytest.raises(UsageError) as excinfo:
        load_manifest(str(missing), "baseline")
    assert "no such baseline file" in str(excinfo.value)
    assert "--manifest" in str(excinfo.value)

    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    with pytest.raises(UsageError) as excinfo:
        load_manifest(str(broken))
    assert "not valid JSON" in str(excinfo.value)

    wrong = tmp_path / "wrong.json"
    wrong.write_text(json.dumps({"hello": "world"}), encoding="utf-8")
    with pytest.raises(UsageError) as excinfo:
        load_manifest(str(wrong))
    assert "not a manifest written by inspect --manifest" in str(excinfo.value)

    no_tools = tmp_path / "no_tools.json"
    no_tools.write_text(json.dumps({"server": {"name": "x"}}), encoding="utf-8")
    with pytest.raises(UsageError) as excinfo:
        load_manifest(str(no_tools))
    assert "tools" in str(excinfo.value)


def test_cli_diff_exit_codes_and_formats(tmp_path, capsys):
    old = manifest(tools=[tool("add")])
    same = manifest(tools=[tool("add")])
    added = manifest(tools=[tool("add"), tool("count")])
    removed = manifest(tools=[tool("count")])
    old_path = write(tmp_path / "old.json", old)
    same_path = write(tmp_path / "same.json", same)
    added_path = write(tmp_path / "added.json", added)
    removed_path = write(tmp_path / "removed.json", removed)

    assert run(["diff", old_path, same_path, "--no-color"]) == 0
    assert "no changes" in capsys.readouterr().out

    assert run(["diff", old_path, added_path, "--no-color"]) == 0
    assert "1 added" in capsys.readouterr().out

    assert run(["diff", old_path, added_path, "--fail-on", "any", "--no-color"]) == 1
    capsys.readouterr()

    assert run(["diff", old_path, removed_path, "--no-color"]) == 1
    capsys.readouterr()

    assert run(["diff", old_path, removed_path, "--fail-on", "none", "--no-color"]) == 0
    capsys.readouterr()

    assert run(["diff", old_path, removed_path, "--format", "json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["breaking"] == 1
    assert payload["changes"][0]["summary"] == "tool 'add' was removed"

    assert run(["diff", old_path, added_path, "--format", "md"]) == 0
    assert capsys.readouterr().out.startswith("# Manifest diff")


def test_cli_diff_reports_bad_input_as_usage_error(tmp_path, capsys):
    broken = tmp_path / "broken.json"
    broken.write_text("[]", encoding="utf-8")
    assert run(["diff", str(broken), str(broken)]) == 2
    assert "error:" in capsys.readouterr().err


def test_bundled_baseline_fixture_matches_the_demo_server(demo_command, tmp_path, capsys):
    """The committed fixture is a real earlier manifest: the live demo server only adds to it."""
    fresh = tmp_path / "demo.json"
    assert run(["inspect", "--stdio", demo_command, "--no-color", "--manifest", str(fresh)]) == 0
    capsys.readouterr()
    fixture = ROOT / "examples" / "baselines" / "demo-tools-0.9.0.json"
    assert run(["diff", str(fixture), str(fresh), "--no-color"]) == 0
    out = capsys.readouterr().out
    assert "no breaking changes" in out
    assert "tool 'word_count' was added" in out
    assert "server version changed from 0.9.0 to 1.0.0" in out
