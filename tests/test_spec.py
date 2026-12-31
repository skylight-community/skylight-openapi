"""Spec validation and hygiene tests for openapi.yaml and docs/conformance.md."""

import importlib.util
import re
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(f"skylight_{name}", SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ss = _load_script("skylight_spec")
gc = _load_script("gen_conformance")


@pytest.fixture(scope="module")
def spec():
    doc, ops = ss.load_spec()
    return doc, ops


def test_the_document_parses_as_openapi_31(spec):
    doc, _ = spec
    assert doc["openapi"] == "3.1.0"
    assert doc["servers"][0]["url"] == "https://app.ourskylight.com"


def test_the_yaml_has_no_duplicate_keys_or_stray_null_entries():
    """Fail on duplicate keys, flow splits, YAML 1.1 coercions, and comment-truncated scalars."""
    raw = ss.SPEC_PATH.read_text(encoding="utf-8")
    lines = raw.splitlines()
    loader = yaml.SafeLoader(raw)
    duplicates: list[tuple[int, str, object]] = []
    empty_nulls: list[tuple[int, str, object]] = []
    non_string_keys: list[tuple[int, str, object]] = []
    yaml11_coercions: list[tuple[int, str, str]] = []
    comment_truncated: list[tuple[int, str, str]] = []

    def walk(node: yaml.Node, trail: str = "") -> None:
        if isinstance(node, yaml.MappingNode):
            seen: dict[object, int] = {}
            for key_node, value_node in node.value:
                key = loader.construct_object(key_node, deep=True)
                line = key_node.start_mark.line + 1
                if not isinstance(key, str):
                    non_string_keys.append((line, trail, key))
                else:
                    if key in seen:
                        duplicates.append((line, trail, key))
                    else:
                        seen[key] = line
                if (
                    isinstance(value_node, yaml.ScalarNode)
                    and value_node.tag == "tag:yaml.org,2002:null"
                    and value_node.value == ""
                ):
                    empty_nulls.append((line, trail, key))
                walk(value_node, f"{trail}.{key}" if trail else str(key))
        elif isinstance(node, yaml.SequenceNode):
            for idx, item in enumerate(node.value):
                walk(item, f"{trail}[{idx}]")
        elif isinstance(node, yaml.ScalarNode):
            if (
                node.tag == "tag:yaml.org,2002:bool" and node.value.lower() not in {"true", "false"}
            ) or node.tag == "tag:yaml.org,2002:timestamp":
                yaml11_coercions.append((node.start_mark.line + 1, trail, node.value))
            if node.style is None and node.start_mark.line == node.end_mark.line:
                tail = lines[node.end_mark.line][node.end_mark.column :].lstrip()
                if tail.startswith("#"):
                    comment_truncated.append((node.end_mark.line + 1, trail, tail))

    try:
        root = loader.get_single_node()
        assert root is not None
        walk(root)
    finally:
        loader.dispose()

    assert duplicates == [], duplicates
    assert empty_nulls == [], empty_nulls
    assert non_string_keys == [], non_string_keys
    assert yaml11_coercions == [], yaml11_coercions
    assert comment_truncated == [], comment_truncated


def test_every_x_skylight_notes_entry_is_a_string(spec):
    """Fail when an unquoted ': ' inside x-skylight-notes parses as a mapping."""
    doc, _ = spec
    bad: list[tuple[str, str, object]] = []

    def walk(obj: object, trail: str = "") -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                path = f"{trail}.{key}" if trail else str(key)
                if key == "x-skylight-notes":
                    if not isinstance(value, list):
                        bad.append((path, type(value).__name__, value))
                    else:
                        for idx, item in enumerate(value):
                            if not isinstance(item, str):
                                bad.append((f"{path}[{idx}]", type(item).__name__, item))
                walk(value, path)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                walk(item, f"{trail}[{idx}]")

    walk(doc)
    assert bad == [], bad


def test_every_operation_carries_a_status_and_the_dated_ones_a_date(spec):
    _, ops = spec
    allowed = {"verified-live", "captured", "inferred", "disputed"}
    for key, op in ops.items():
        assert op.get("x-skylight-status") in allowed, key
        if op["x-skylight-status"] == "verified-live":
            assert re.search(r"\d{4}-\d{2}-\d{2}", str(op.get("x-skylight-verified", ""))), key
        elif op["x-skylight-status"] == "captured":
            # a capture may be known to the month only
            assert re.search(r"\d{4}-\d{2}(-\d{2})?", str(op.get("x-skylight-verified", ""))), key
        assert op["operationId"] and op.get("summary"), key
        assert op.get("x-skylight-notes") or op["x-skylight-status"] == "verified-live", key


def test_every_reference_resolves(spec):
    doc, _ = spec
    text = yaml.safe_dump(doc)
    refs = set(re.findall(r"\$ref: '#/components/([a-zA-Z]+)/([A-Za-z0-9_]+)'", text))
    for kind, name in refs:
        assert name in doc["components"][kind], f"$ref #{kind}/{name} does not resolve"


def test_operation_ids_are_unique(spec):
    _, ops = spec
    ids = [op["operationId"] for op in ops.values()]
    assert len(ids) == len(set(ids))


def test_the_messages_gate_is_declared_on_exactly_the_messages_routes(spec):
    _, ops = spec
    gated = {
        key
        for key, op in ops.items()
        if any(
            isinstance(p, dict) and p.get("$ref", "").endswith("/GateUserAgent")
            for p in op.get("parameters", [])
        )
    }
    messages = {key for key in ops if "nudge" in key[1]}
    assert gated == messages, sorted(gated ^ messages)
    params = yaml.safe_dump(spec[0]["components"]["parameters"])
    assert "SkylightMobile (web)" in params and "2026-12-14" in params


def test_the_committed_conformance_matrix_matches_the_spec_operations(spec):
    _, ops = spec
    existing = (REPO / "docs" / "conformance.md").read_text(encoding="utf-8")
    assert gc.check(existing, ops) == []


def test_the_matrix_declares_no_unmodelled_client_operations():
    text = (REPO / "docs" / "conformance.md").read_text(encoding="utf-8")
    line = next(
        ln for ln in text.splitlines() if ln.startswith("Client operations the spec does not model")
    )
    assert line.endswith("none"), line


def test_conformance_check_detects_library_drift():
    spec_ops = {("get", "/api/frames"): {"operationId": "listFrames"}}
    matrix = "| GET `/api/frames` | `listFrames` | verified-live | ✓ `get_frames` | — | — |\n"
    assert gc.check(matrix, spec_ops, {("get", "/api/frames"): {"get_frames"}}) == []
    drifted = gc.check(matrix, spec_ops, {})
    assert len(drifted) == 1 and "GET /api/frames" in drifted[0]


def test_resolve_integration_accepts_repo_root_and_file(tmp_path):
    api_py = tmp_path / "custom_components" / "skylight" / "api.py"
    api_py.parent.mkdir(parents=True)
    api_py.write_text("# stub\n", encoding="utf-8")
    assert gc._resolve_integration(tmp_path) == api_py
    assert gc._resolve_integration(api_py) == api_py
    assert gc._resolve_integration(tmp_path / "missing") is None


def test_blood_operations_returns_empty_without_blood_files(tmp_path):
    assert ss.blood_operations(tmp_path) == {}
    assert ss.blood_operations(tmp_path / "nonexistent") == {}


def test_covers_restricts_device_action_template_to_sleep_routes():
    client_ops = {("post", "/api/frames/{}/devices/{}/{}")}
    assert ss.covers(client_ops, ("post", "/api/frames/{}/devices/{}/start_sleep"))
    assert ss.covers(client_ops, ("post", "/api/frames/{}/devices/{}/end_sleep"))
    assert not ss.covers(client_ops, ("post", "/api/frames/{}/devices/{}/alarms"))
    assert not ss.covers(client_ops, ("post", "/api/frames/{}/devices/{}/sleep_schedule_blocks"))
    assert not ss.covers(client_ops, ("post", "/api/frames/{}/devices/{}/unknown_action"))
    assert not ss.covers(client_ops, ("post", "/api/frames/{}/devices/{}/alarms/{}"))
    assert not ss.covers(client_ops, ("get", "/api/frames/{}/devices/{}/start_sleep"))
    # Wrong-verb wildcard does not expand.
    assert not ss.covers(
        {("get", "/api/frames/{}/devices/{}/{}")},
        ("get", "/api/frames/{}/devices/{}/start_sleep"),
    )
    # Explicit matches still pass.
    assert ss.covers(
        {("post", "/api/frames/{}/devices/{}/alarms")},
        ("post", "/api/frames/{}/devices/{}/alarms"),
    )
    # Single-use iterables are not exhausted before expansion matching.
    assert ss.covers(iter(client_ops), ("post", "/api/frames/{}/devices/{}/end_sleep"))


def test_modelled_restricts_device_action_template_to_sleep_routes():
    action_key = ("post", "/api/frames/{}/devices/{}/{}")
    start_sleep = ("post", "/api/frames/{}/devices/{}/start_sleep")
    end_sleep = ("post", "/api/frames/{}/devices/{}/end_sleep")
    create_alarm = ("post", "/api/frames/{}/devices/{}/alarms")
    create_block = ("post", "/api/frames/{}/devices/{}/sleep_schedule_blocks")

    assert ss.modelled(action_key, {start_sleep, end_sleep})
    assert ss.modelled(action_key, iter((start_sleep, end_sleep)))
    assert not ss.modelled(action_key, {start_sleep})
    assert not ss.modelled(action_key, {end_sleep})
    assert not ss.modelled(action_key, {create_alarm, create_block})
    assert not ss.modelled(
        ("post", "/api/frames/{}/devices/{}/unknown_action"), {start_sleep, end_sleep}
    )
    assert not ss.modelled(("post", "/api/frames/{}/devices/{}/foo/{}"), {create_alarm})
    assert not ss.modelled(("post", "/api/frames/{}/other/{}"), {("post", "/api/frames/{}/other/x")})
    assert not ss.modelled(("get", "/api/frames/{}/devices/{}/{}"), {start_sleep, end_sleep})
    assert ss.modelled(create_alarm, {create_alarm})
    assert not ss.modelled(create_alarm, {start_sleep, end_sleep})


def test_conformance_matrix_does_not_mark_alarm_or_schedule_creates_covered():
    text = (REPO / "docs" / "conformance.md").read_text(encoding="utf-8")
    rows: dict[str, list[str]] = {}
    for line in text.splitlines():
        if line.startswith("| ") and (" `/api" in line or " `/oauth" in line):
            parts = [p.strip() for p in line.strip("|").split("|")]
            rows[parts[1].strip("`")] = parts[3:6]

    assert all(cell != "✓ (action route)" for cell in rows["createAlarm"])
    assert all(cell != "✓ (action route)" for cell in rows["createSleepScheduleBlock"])
    assert all(cell.startswith("✓") for cell in rows["startSleep"])
    assert all(cell.startswith("✓") for cell in rows["endSleep"])
