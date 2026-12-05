# Dimension 1 (Access): access preferences + experience profile

**Status: implemented** (backend contract). The screens that use it live in the wallet app (Mifos Pay) and are **planned**.

| | |
|---|---|
| **Barrier** | Control and autonomy: complex screens, small text, poor connectivity |
| **Dimension** | 1, Access (brief: simplified/beginner mode, accessibility mode, offline/lightweight mode, context-aware accessibility) |
| **Layer** | `backend/product-services/access` (FastAPI router, tables `acc_*`) |
| **Data** | Only what the user chose. Two request headers (`Save-Data`, `ECT`) are read for the current answer and never stored. Nothing is inferred about the person |

## Endpoints (all user-scoped, user id from auth)

| Method | Path | What |
|---|---|---|
| GET | `/api/v1/access/preferences` | My choices, or the defaults (`is_default: true`) |
| PATCH | `/api/v1/access/preferences` | Change some: `interface_mode` (`standard`/`simplified`), `guided_help`, `text_size` (`normal`/`large`/`xlarge`), `high_contrast`, `reduce_motion`, `screen_reader_hints`, `low_data` (`auto`/`on`/`off`) |
| DELETE | `/api/v1/access/preferences` | Forget my choices |
| GET | `/api/v1/access/profile` | How the app should adapt now, with a reason (fr + ar) for each decision |

## Profile rules (`access-profile-v1`, deterministic)

1. `low_data=on/off` is the user's choice and always wins. With `auto`, the lite mode turns on when the phone sends `Save-Data: on` or the network is `slow-2g`/`2g` (`ECT` header).
2. `simplified` mode also turns on guided help.
3. On a `slow-2g`/`2g` network, USSD is suggested unless the user's USSD phone is already active.
4. The language comes from dimension 4 (`get_user_language`), the single owner of the language; otherwise `fr` with a reason saying so.

## Wiring

```python
import access
access.configure(engine_or_url); access.init_db()
app.include_router(access.router)
access.hooks.wire()   # language from notifications, USSD status from ussd (each only if importable)
```

## Planned (not built)

- Voice guidance (brief: voice banking): needs reliable Arabic/Derja speech and careful authentication.
- Trusted assistance (a helper with narrow, revocable rights): to agree with dimension 4, which owns trusted contacts.
- Offline cache and queued non-financial actions: client-side, in the wallet app.
