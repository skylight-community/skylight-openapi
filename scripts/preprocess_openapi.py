#!/usr/bin/env python3
"""Fold x-skylight-* provenance and wire notes into operation descriptions.

Reads openapi.yaml without modifying it and writes an OpenAPI 3.1 JSON
document whose operation descriptions lead with the provenance status,
verification date, and wire notes.

    python scripts/preprocess_openapi.py -o build/openapi-docs.json
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skylight_spec as ss  # noqa: E402

STATUS_BADGES: dict[str, str] = {
    "verified-live": "🟢 `verified-live`",
    "captured": "🟡 `captured`",
    "inferred": "🟠 `inferred`",
    "disputed": "🔴 `disputed`",
}

_FENCE_OPEN = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")
_ANGLE_PLACEHOLDER = re.compile(r"<([A-Za-z][A-Za-z0-9_ -]*)>")
_PROVENANCE_LINE = re.compile(r"^  ([a-z-]+)\s+—\s+(.*)$")


def _escape_inline(paragraph: str) -> str:
    """Escape bare <placeholder> tokens in one paragraph outside backtick code spans."""
    out: list[str] = []
    n = len(paragraph)
    i = 0
    prose_start = 0

    def flush_prose(end: int) -> None:
        if end > prose_start:
            out.append(_ANGLE_PLACEHOLDER.sub(r"&lt;\1&gt;", paragraph[prose_start:end]))

    while i < n:
        if paragraph[i] == "\\" and i + 1 < n and paragraph[i + 1] == "`":
            i += 2
            continue
        if paragraph[i] == "`":
            j = i
            while j < n and paragraph[j] == "`":
                j += 1
            run_len = j - i
            # Find a matching closing run of exact length run_len.
            k = j
            close_end = -1
            while k < n:
                if paragraph[k] == "`":
                    m = k
                    while m < n and paragraph[m] == "`":
                        m += 1
                    if m - k == run_len:
                        close_end = m
                        break
                    k = m
                else:
                    k += 1
            if close_end != -1:
                flush_prose(i)
                out.append(paragraph[i:close_end])
                i = close_end
                prose_start = i
                continue
            i = j
            continue
        i += 1

    flush_prose(n)
    return "".join(out)


def escape_angle_placeholders(text: str) -> str:
    """Escape bare <placeholder> tokens outside inline code spans and fenced blocks.

    CommonMark treats tokens such as <master>, <chore_id>, <neighbour id>, or
    <frame-id> as raw HTML tags, which HTML renderers strip from prose.
    """
    out: list[str] = []
    prose_buf: list[str] = []
    fence: tuple[str, int] | None = None

    def flush_buf() -> None:
        if prose_buf:
            out.append(_escape_inline("".join(prose_buf)))
            prose_buf.clear()

    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        if fence is not None:
            out.append(line)
            ch, length = fence
            stripped = body.lstrip(" \t")
            indent = len(body) - len(stripped)
            if indent <= 3:
                run = 0
                while run < len(stripped) and stripped[run] == ch:
                    run += 1
                if run >= length and stripped[run:].strip(" \t") == "":
                    fence = None
            continue

        match = _FENCE_OPEN.match(body)
        if match and (match.group(1)[0] == "~" or "`" not in match.group(2)):
            flush_buf()
            fence = (match.group(1)[0], len(match.group(1)))
            out.append(line)
            continue

        if body.strip(" \t") == "":
            flush_buf()
            out.append(line)
            continue

        prose_buf.append(line)

    flush_buf()
    return "".join(out)


def format_note(note: Any) -> str:
    """Convert one x-skylight-notes item to a single Markdown bullet string.

    Unquoted ': ' sequences inside YAML list items parse as one-entry dicts;
    join them back so no note text is lost.
    """
    if isinstance(note, dict):
        return "; ".join(f"{key}: {value}" for key, value in note.items()).strip()
    return str(note).strip()


def format_info_description(text: str) -> str:
    """Turn the indented provenance legend into a Markdown bullet list."""
    out: list[str] = []
    in_legend = False
    for line in text.splitlines():
        match = _PROVENANCE_LINE.match(line)
        if match:
            status, detail = match.groups()
            if not in_legend:
                if out and out[-1] != "":
                    out.append("")
                in_legend = True
            badge = STATUS_BADGES.get(status, f"`{status}`")
            out.append(f"- {badge} — {detail}")
        else:
            if in_legend:
                if line != "":
                    out.append("")
                in_legend = False
            out.append(line)
    return escape_angle_placeholders("\n".join(out)) + ("\n" if text.endswith("\n") else "")


def build_operation_description(op: dict[str, Any]) -> str:
    """Build an operation description with provenance and notes folded in."""
    sections: list[str] = []

    status = op.get("x-skylight-status")
    verified = op.get("x-skylight-verified")
    if status or verified:
        header_parts: list[str] = []
        if status:
            badge = STATUS_BADGES.get(str(status), f"`{status}`")
            header_parts.append(f"**Status:** {badge}")
        if verified:
            header_parts.append(f"**Verified:** {escape_angle_placeholders(str(verified))}")
        sections.append("> " + " · ".join(header_parts))

    existing = op.get("description")
    if isinstance(existing, str) and existing.strip():
        sections.append(escape_angle_placeholders(existing.strip()))

    notes = op.get("x-skylight-notes")
    if isinstance(notes, list) and notes:
        bullets = [f"- {escape_angle_placeholders(format_note(note))}" for note in notes]
        sections.append("**Wire notes & traps:**\n\n" + "\n".join(bullets))

    return "\n\n".join(sections)


def preprocess(doc: dict[str, Any]) -> dict[str, Any]:
    """Return a deep copy of the OpenAPI document with descriptions enriched."""
    out = copy.deepcopy(doc)

    info = out.get("info")
    if isinstance(info, dict) and isinstance(info.get("description"), str):
        info["description"] = format_info_description(info["description"])

    paths = out.get("paths")
    if isinstance(paths, dict):
        for item in paths.values():
            if not isinstance(item, dict):
                continue
            for verb in ss.METHODS:
                op = item.get(verb)
                if not isinstance(op, dict):
                    continue
                description = build_operation_description(op)
                if description:
                    op["description"] = description

    return out


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument(
        "-i",
        "--input",
        type=Path,
        default=ss.SPEC_PATH,
        help="path to source openapi.yaml",
    )
    ap.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ss.REPO_ROOT / "build" / "openapi-docs.json",
        help="path to write preprocessed OpenAPI 3.1 JSON",
    )
    args = ap.parse_args()

    doc = yaml.safe_load(args.input.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"Expected mapping root in {args.input}")

    transformed = preprocess(doc)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(transformed, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
