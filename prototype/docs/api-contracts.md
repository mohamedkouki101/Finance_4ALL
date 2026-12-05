# API contracts

Base URL (local): `http://127.0.0.1:8000`. Interactive docs: `/docs`.
Status: **functional** (real logic) · **mocked** (fake response) · **simulated** (stands in for a real-world integration).

## Conventions
- Auth: `Authorization: Bearer <token>`. The user id comes only from the token; any user id in a query, header or body is ignored. Auth itself is **simulated** (demo tokens from `FINFORALL_DEMO_TOKENS`).
- Errors: `{"error": {"code", "message", "details"}}` with codes `unauthorized` (401), `not_found` (404), `conflict` (409), `validation_error` (422), `unavailable` (503).
- Lists: `limit` (1–50, default 20) and `offset`; response has `items`, `total`, `limit`, `offset`.
- Languages: `lang=fr|ar`. Currency TND, shown as DT. Dates ISO-8601.
- Retryable writes take an `Idempotency-Key` header (in-memory store until the DB exists).

## Endpoints

| Method · Path | Auth | Status | Notes |
|---|---|---|---|
| `GET /health` | no | functional | `{"status": "ok"}` |
| `GET /api/v1/me` | yes | functional (auth simulated) | `{"user_id"}` |
| `GET /api/v1/insurance/products?lang&type&limit&offset` | no | functional · data **simulated** | Catalog cards, no personal data |
| `GET /api/v1/insurance/products/{id}?lang` | no | functional · data **simulated** | 404 if unknown |
| `GET /api/v1/insurance/compare?ids=a,b[,c]&lang` | no | functional · data **simulated** | 422 unless 2–3 ids, 404 if one is unknown |
| `GET /api/v1/consents` | yes | functional | Both purposes, `granted: false` by default |
| `POST /api/v1/consents` | yes | functional | `{purpose: insurance_personalization\|cashflow_headsup, granted}`. Optional `Idempotency-Key` (409 if reused with another body). Withdrawing personalization deletes stored suggestions and feedback |
| `GET /api/v1/insurance/suggestions?lang` | yes | functional · activity from **Fineract** (`FINFORALL_ACTIVITY_SOURCE=fineract`, synthetic history) or **simulated** personas (default) | No consent → `{consent_required: true}`. Else up to 3 `{product_type, title, reason, rule_id, rule_version, count, period_days}` + `insufficient_data`, `ignored_uncategorized`. 503 if the activity source is down |
| `POST /api/v1/insurance/feedback` | yes | functional | `{product_type, value: useful\|not_for_me\|reset}`. 403 `consent_required` without consent, 404 unknown card. `not_for_me` hides the card from suggestions for 90 days |

| `GET /api/v1/insurance/feedback` | yes | functional | The user's own answers (for Settings → undo "Not for me") |
| `GET /demo/` | no | demo | Protection web screen (stand-in for the Mifos Pay screen), calls the endpoints above |

Planned: `GET /api/v1/insights/cashflow-headsup` (F7).

## Demo users (synthetic personas)
`baya`, `producer`, `shopkeeper`, `parent`, `newuser` — data in `prototype/data/synthetic/personas/`. Example: `FINFORALL_DEMO_TOKENS=demo-baya:baya,demo-producer:producer,demo-shop:shopkeeper,demo-parent:parent,demo-new:newuser`
