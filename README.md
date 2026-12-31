# skylight-openapi

Canonical wire contract for the [Skylight Calendar](https://www.ourskylight.com/)
REST API (`https://app.ourskylight.com`): an OpenAPI 3.1 specification with
per-operation verification provenance, per-domain wire digests, and a
cross-client conformance matrix.

## What is in this repo

- **[Rendered API docs](https://skylight-community.github.io/skylight-openapi/)**
  — Interactive HTML reference built from `openapi.yaml` via Redocly on GitHub
  Pages, with provenance badges and wire notes folded into each operation.
- **[openapi.yaml](openapi.yaml)** — OpenAPI 3.1 contract. Every operation
  carries `x-skylight-status` (`verified-live`, `captured`, `inferred`, or
  `disputed`), `x-skylight-verified` (probe date and method), and
  `x-skylight-notes`.
- **[docs/conformance.md](docs/conformance.md)** — Generated matrix mapping
  each spec operation to the clients that implement it.
- **Domain digests (`docs/`)** — Server behavior, synthetic request/response
  shapes, traps tables, and open questions that an OpenAPI schema cannot
  express:
  - [auth](docs/auth.md) — OAuth2 + PKCE sign-in, token refresh, MFA
  - [calendar](docs/calendar.md) — Events, source calendars, categories
  - [chores](docs/chores.md) — Chores, recurrence, completions, deletes
  - [devices](docs/devices.md) — Settings, sleep/wake, Buddy alarms
  - [lists](docs/lists.md) — Grocery and to-do lists and items
  - [meals](docs/meals.md) — Sittings, slots, recipes
  - [messages](docs/messages.md) — Full-screen frame Messages (wire `/nudges`) and [probe contract](docs/messages-wire-contract.md)
  - [photos](docs/photos.md) — Photo stream (wire `/messages`), albums, S3 uploads
  - [rewards](docs/rewards.md) — Stars, rewards, Task Box
  - [testing](docs/testing.md) — Live-probe discipline and ledger rules

## Clients checked against this contract

| Repo | What it is |
|---|---|
| [skylight-community/skylight-api](https://github.com/skylight-community/skylight-api) | Async Python SDK (`pip install skylight_api`), designed for Home Assistant |
| [skylight-community/skylight_calendar](https://github.com/skylight-community/skylight_calendar) | Home Assistant integration (HACS) |
| [skylight-community/skylight-cli](https://github.com/skylight-community/skylight-cli) | Terminal client written in Blood |

## Global wire rules

- **The spec leads.** Clients are checked against `openapi.yaml`, never the
  reverse. Status changes require the dated probe that earned them.
- **Synthetic IDs only.** This repository is public. Never commit real
  household, frame, category, device, member, or email identifiers.
- **Flat writes by default.** Writes are flat JSON unless the operation states
  otherwise. Sending a JSON:API envelope to a flat route silently drops fields.
  A `200` on an update proves nothing — always re-GET to verify.
- **Client headers.** Most routes use `Skylight-Api-Version: 2026-05-01` and a
  browser-grade `User-Agent`. Messages routes (`/nudges`) require the delivery
  gate (`User-Agent: SkylightMobile (web)`, `Skylight-Api-Version: 2026-12-14`,
  plus `Origin`/`Referer`) or the message is accepted and never renders.
- **Opaque IDs.** IDs are `[A-Za-z0-9_-]` tokens; build request paths from
  validated segments only.
- **App nouns, not wire slugs.** Clients name surfaces after the app:
  `messages` for frame Messages (wire `/nudges`) and `photos` for the photo
  stream (wire `/messages`).

## Validation and contributing

```bash
uv venv --python 3.12 .venv
uv pip install -e '.[dev]' --python .venv/bin/python
.venv/bin/openapi-spec-validator openapi.yaml
.venv/bin/python scripts/gen_conformance.py --check
.venv/bin/python -m pytest -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for status rules, YAML formatting rules,
and how to record new probe findings.

## License

MIT — see [LICENSE](LICENSE).
