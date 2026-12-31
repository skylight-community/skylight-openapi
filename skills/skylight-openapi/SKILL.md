---
name: skylight-openapi
description: Use when working on or against the Skylight wire — reading the API contract, changing wire behavior in any client (skylight-api, pyskylight, skylight_calendar, skylight-cli), or recording a probed wire fact.
---

# skylight-openapi — the wire contract

This repo owns the Skylight wire's single source of truth: `openapi.yaml`
(rendered at <https://skylight-community.github.io/skylight-openapi/>), the
per-domain digests in `docs/` (traps, request/response shapes, provenance),
and the cross-client conformance matrix (`docs/conformance.md`). The clients —
skylight-api, pyskylight, skylight_calendar, skylight-cli — carry pointers to
this protocol, never copies.

## For agents working in this repo

In-repo rules live in [AGENTS.md](../../AGENTS.md): the spec leads, provenance
is strict, synthetic IDs only, YAML hygiene, and digests are updated alongside
the spec. Run the three verification checks before committing (listed there).

## For agents working in the client repos

- **Read the operation before touching wire behavior.** Before changing code
  that builds a request, encodes a body, or parses a reply, read that
  operation's entry in `openapi.yaml` and its domain digest — clone this repo
  or browse the rendered spec. The rendered page is for reading; the raw file
  is for programmatic work.
- **A wire change is spec-first.** Record the fact here first — the
  operation's notes and provenance, plus the matching digest — through a PR
  (CI lints and previews it), then change the client, referencing the spec
  PR. A client change that bends the wire without a spec PR is drift.
- **Disagreement is settled by probe, not by edit.** When a client and the
  spec disagree, settle the fact with a dated live probe, record it here
  under the provenance rules, then fix the client. Never edit the spec to
  match a client bug or a guess. Worked example: the 2026-12-31
  delete/`apply_to` probe (skylight_calendar#95), which replaced the spec's
  own enum with the values the wire actually accepts.
- **Probes are net-zero.** PROBE-labeled synthetic records on your own
  profile, everything deleted in the same run, final read-back clean,
  structure-only output — never tokens. The discipline:
  [docs/testing.md](../../docs/testing.md).
