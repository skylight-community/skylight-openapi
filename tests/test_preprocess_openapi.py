"""Tests for scripts/preprocess_openapi.py."""

import copy
import importlib.util
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(f"skylight_{name}", SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pp = _load_script("preprocess_openapi")
ss = _load_script("skylight_spec")


def test_build_operation_description_folds_status_verified_and_notes():
    op = {
        "x-skylight-status": "verified-live",
        "x-skylight-verified": "2026-12-28 (probe)",
        "x-skylight-notes": [
            "First trap with <chore_id>, <neighbour id>, and <frame-id>.",
            {"Key phrase": "value after unquoted colon."},
        ],
    }
    desc = pp.build_operation_description(op)
    assert desc.startswith(
        "> **Status:** 🟢 `verified-live` · **Verified:** 2026-12-28 (probe)\n\n"
    )
    assert "**Wire notes & traps:**" in desc
    assert "- First trap with &lt;chore_id&gt;, &lt;neighbour id&gt;, and &lt;frame-id&gt;." in desc
    assert "- Key phrase: value after unquoted colon." in desc


def test_build_operation_description_handles_missing_verified_and_preserves_existing():
    op = {
        "x-skylight-status": "inferred",
        "description": "Existing summary using `<raw>` code.",
        "x-skylight-notes": ["Verify with a probe."],
    }
    desc = pp.build_operation_description(op)
    assert desc == (
        "> **Status:** 🟠 `inferred`\n\n"
        "Existing summary using `<raw>` code.\n\n"
        "**Wire notes & traps:**\n\n"
        "- Verify with a probe."
    )


def test_escape_angle_placeholders_preserves_multi_backtick_and_fenced_blocks():
    text = (
        "Outside <frame-id> and ``<chore_id>`` stay distinct.\n"
        "```sh\n"
        "echo `<raw>` <kept>\n"
        "```\n"
        "~~~\n"
        "<also_kept>\n"
        "~~~\n"
        "After <neighbour id>.\n"
    )
    out = pp.escape_angle_placeholders(text)
    assert "Outside &lt;frame-id&gt; and ``<chore_id>`` stay distinct." in out
    assert "echo `<raw>` <kept>" in out
    assert "<also_kept>" in out
    assert "After &lt;neighbour id&gt;." in out


def test_escape_angle_placeholders_commonmark_edge_cases():
    # Empty fence does not desync following prose and fence
    assert (
        pp.escape_angle_placeholders("```\n```\n<after>\n```\n<inside>\n```")
        == "```\n```\n&lt;after&gt;\n```\n<inside>\n```"
    )
    # Longer closing fence closes the block
    assert (
        pp.escape_angle_placeholders("```\n<in>\n````\n<out>\n```\n<in2>\n```")
        == "```\n<in>\n````\n&lt;out&gt;\n```\n<in2>\n```"
    )
    # Longer inner backtick run does not close a shorter inline span early
    assert (
        pp.escape_angle_placeholders("``foo```bar`` <strip_me> `real` <keep_me>")
        == "``foo```bar`` &lt;strip_me&gt; `real` &lt;keep_me&gt;"
    )
    # Unmatched backtick does not swallow across blank lines
    assert (
        pp.escape_angle_placeholders("Oops ` typo\n\nMiddle <strip_me>\n\nUse `real` and <keep>.")
        == "Oops ` typo\n\nMiddle &lt;strip_me&gt;\n\nUse `real` and &lt;keep&gt;."
    )
    # Unclosed fence protects to EOF and CRLF tilde fences work
    assert pp.escape_angle_placeholders("```sh\n<kept>\n") == "```sh\n<kept>\n"
    assert (
        pp.escape_angle_placeholders("~~~sh\r\n<in>\r\n~~~\r\n<out>")
        == "~~~sh\r\n<in>\r\n~~~\r\n&lt;out&gt;"
    )
    # Escaped backtick does not open a code span
    assert (
        pp.escape_angle_placeholders(r"\`not code <strip_me> `code` <keep_me>")
        == r"\`not code &lt;strip_me&gt; `code` &lt;keep_me&gt;"
    )


def test_format_info_description_bullets_legend_and_escapes_placeholders():
    raw = (
        "Provenance. Every operation carries x-skylight-status:\n"
        "  verified-live — exercised live\n"
        "  captured     — observed in HAR\n"
        "Never promote a status without a probe.\n"
        "Composite ids use <series>-<date>[-<HHMM>] and `<literal>`.\n"
    )
    out = pp.format_info_description(raw)
    assert "- 🟢 `verified-live` — exercised live" in out
    assert "- 🟡 `captured` — observed in HAR" in out
    assert "\n\nNever promote a status without a probe." in out
    assert "&lt;series&gt;-&lt;date&gt;[-&lt;HHMM&gt;]" in out
    assert "`<literal>`" in out


def test_preprocess_does_not_mutate_input_and_covers_all_spec_operations():
    doc, ops = ss.load_spec()
    original = copy.deepcopy(doc)

    transformed = pp.preprocess(doc)
    assert doc == original

    # Ensure JSON serialization succeeds and <neighbour id> is escaped in rendered descriptions.
    json.dumps(transformed, ensure_ascii=False)
    move_desc = transformed["paths"][
        "/api/frames/{frame_id}/lists/{list_id}/list_items/{item_id}/move"
    ]["post"]["description"]
    assert "&lt;neighbour id&gt;" in move_desc
    assert "<neighbour id>" not in move_desc

    count = 0
    for path, item in transformed["paths"].items():
        for verb in ss.METHODS:
            if verb in item:
                count += 1
                desc = item[verb].get("description", "")
                assert desc.startswith("> **Status:**"), (verb, path)
    assert count == len(ops)
