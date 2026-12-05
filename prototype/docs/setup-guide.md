# FINFORALL setup guide

Local prototype only: synthetic data, no real money, not a production or regulated system.

## 1. Fineract (ledger) in Docker

**Status: implemented (local).** Apache Fineract **1.16.1** plus its own PostgreSQL run in Docker.
It's reachable from this PC only, at `http://localhost:8090/fineract-provider/api/v1/`.

### Prerequisites
- Docker Desktop running (Windows). From WSL, either enable *Settings → Resources → WSL Integration*
  or call `docker.exe` / run the commands below in PowerShell.
- About 2 GB of free RAM for Fineract. The first build downloads about 470 MB (the Apache release binary).

### First start
```powershell
cd C:\Users\ASUS\Desktop\Projects\FINFORALL\prototype
copy .env.example .env      # then replace every change-me with a long random value
docker compose -f infrastructure/docker-compose.yml --env-file .env up -d --build
```
On first start Fineract creates its schema, which takes 1–3 minutes. Check that it's up:
```powershell
curl http://localhost:8090/fineract-provider/actuator/health
# {"status":"UP",...}
```

### Calling the API
Every request needs the tenant header and HTTP Basic auth:
```powershell
curl -u mifos:password -H "Fineract-Platform-TenantId: default" `
  http://localhost:8090/fineract-provider/api/v1/offices
```
- **Tenant:** `default`
- **Admin user:** `mifos` / `password`. This is Fineract's built-in default and is publicly known.
  That's acceptable only because the port is bound to `127.0.0.1`. Change it before exposing Fineract
  anywhere else, and never give these admin credentials to the mobile app, the LLM, or logs
  (see CLAUDE.md §9). The backend should get its own least-privilege Fineract user.

### Everyday commands (run from `prototype/`)
| Task | Command |
|---|---|
| Start | `docker compose -f infrastructure/docker-compose.yml --env-file .env up -d` |
| Stop (keeps data) | `docker compose -f infrastructure/docker-compose.yml --env-file .env down` |
| Logs | `docker compose -f infrastructure/docker-compose.yml --env-file .env logs -f fineract` |
| **Wipe all Fineract data** | `docker compose -f infrastructure/docker-compose.yml --env-file .env down -v` |

`.env` passwords are only applied when the database volume is first created. If you change them later,
wipe the volume with `down -v`; otherwise Fineract can't log in to its database.

### How it's built and why
| Choice | Reason |
|---|---|
| Built from the Apache **release binary** (`fineract/Dockerfile`, SHA-512 checked) | Docker Hub's `apache/fineract` has only per-commit development images, with no release tags. Pinning a release keeps every machine and the demo on the same version. |
| Runtime image `azul/zulu-openjdk-alpine:25-jre-headless` | The same base image Fineract 1.16.1's own build uses |
| Separate `fineract-db` container, **no host port** | Fineract owns its database. FINFORALL must never read or write it directly; it uses the REST API only. |
| Plain HTTP on `127.0.0.1` | Upstream uses a self-signed HTTPS certificate that local clients would have to trust. Local-only HTTP avoids that. **Not suitable for LAN or internet hosting.** |
| Host port **8090** | Port 8080 is used by the Mifos Pay web dev server |
| Tenant timezone `Africa/Tunis` | The upstream default is `Asia/Kolkata` |
| `fineract/postgres-init/01-init.sh` | Copied unchanged from Fineract 1.16.1 (Apache-2.0): creates the `fineract_tenants` and `fineract_default` databases |

Upstream reference: `docker-compose-postgresql.yml` and `config/docker/` at tag `1.16.1` in
<https://github.com/apache/fineract>.

### Known limitations
- Single node, no backups, HTTP only. Not for production or for hosting beyond this PC.
- No seed data yet. Synthetic personas are loaded through the REST API in a later step.
- Mifos Pay still points at the public demo server until `app-profile/app.yaml` is switched
  (desktop/web: `http://localhost:8090/`; Android emulator: `http://10.0.2.2:8090/`, which may also need a cleartext-traffic exception).

## 2. Mifos Pay (wallet app)

**Status: upstream app, runs unmodified** (currently against the public Mifos demo server).
Open `prototype/mobile/mifos-pay` in Android Studio with JDK 17 and run `cmp-desktop`, `cmp-android` or `cmp-web-js`.
Or, from PowerShell in that folder: `.\gradlew.bat :cmp-desktop:jvmRun`.
