# Architecture

The diagram is [`architecture.drawio`](architecture.drawio) (open with draw.io / diagrams.net, or the VS Code "Draw.io Integration" extension). It has 9 pages: read me, overview, backend modules, feature map, events, USSD flow, AI Copilot, escrow, security.

If the diagram and `CLAUDE.md` disagree, `CLAUDE.md` wins.

## Diagram updates still to make (decisions of 2026-12-05)

| Page | Change |
|---|---|
| 1 Overview | Remove `ntfy.sh` and "push (ntfy) now": alerts are **in-app only**. Note Mifos Pay → Fineract as the one allowed exception to the adapter rule |
| 2 Backend modules | Folder names with underscores: `api_gateway/`, `ai_engine/`, `mifos_integration/`, `product_services/`. `circles/` is decided (no longer dashed). Insurance = info-only catalog. Remove the "hyphen" open point |
| 3 Feature map | Community row = **Circles** (rotating pot or shared goal). Rewards = points for saving toward a goal. Alerts = large single transaction + low balance. Insurance = info-only, P2 |
| 4 Events | Debrief ready via app only (no USSD menu 3). "Alert delivered" = in-app notification |
| 5 USSD flow | Menu v1: `1` Balance, `2` Send, `0` Language. Remove `3` Daily debrief and `4` Community. Alerts row: in-app, not ntfy |
| 7 Escrow | Roles decided: buyer creates/funds/confirms/disputes, seller marks delivered, **admin/mediator** resolves a dispute → REFUNDED **or RELEASED** |
| 3 Feature map | Optionally add the P1 backlog items: secure transaction handshake (5.9), duplicate detection (5.14), readable history (5.24) |

Full decisions log: [`specs/roadmap/roadmap.md`](../../specs/roadmap/roadmap.md).
