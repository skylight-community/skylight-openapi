# AGENTS.md

Instructions for coding agents working in `skylight-community/skylight-openapi`.

## Core rules

- **The spec leads.** Never edit `openapi.yaml` to match a client bug or guess.
  Update `openapi.yaml` directly; never regenerate it from fragment files.
- **Provenance is strict.** Only promote `x-skylight-status` to `verified-live`
  with a dated probe and method in `x-skylight-verified`. If a probe
  contradicts an earlier claim, mark the operation `disputed` and record both
  claims in `x-skylight-notes`.
- **Synthetic IDs only.** This repository is public. Never commit real frame,
  category, device, member, or email identifiers. Before committing, grep
  touched files for `[0-9]{6,}|@` and confirm every match is synthetic
  (see the synthetic-ID map in `CONTRIBUTING.md`).
- **YAML hygiene.** Quote every date in `x-skylight-verified`. Keep prose out
  of `{ }` flow mappings (use block style for descriptions and notes).
- **Update digests alongside the spec.** When recording a probed fact, update
  the matching domain digest in `docs/<domain>.md` (especially its traps table).

## Verification before committing

Run all three checks:

```bash
openapi-spec-validator openapi.yaml
python scripts/gen_conformance.py --check
python -m pytest -v
```

## Reference docs

- Full contribution rules and synthetic-ID map: [CONTRIBUTING.md](CONTRIBUTING.md)
- Wire digests and traps: `docs/*.md`
- Client conformance matrix: [docs/conformance.md](docs/conformance.md)
