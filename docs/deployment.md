# Deployment and operations

Find the optional Windows WASM worker, current provider configuration and December verification in [Transformation](transformation.md).

Docker configuration is provided but has **not been built or run on the restricted Windows host**. A dependency-complete staging verification is required before shared or production use. The local SQLite application and production-oriented deployment configuration have separate verification scopes.

## Local configuration

Run the API from `backend` so relative database/object/key paths resolve consistently. Defaults use `backend/runtime/nexus.db`, `backend/runtime/objects`, an embedded worker and public downloads disabled. Local generated credentials and encryption keys must remain private. Back them up before changing environments.

For a fresh installation, install Python dependencies from `backend/requirements-dev.txt`. On Windows use a Python version for which RDKit supplies a wheel. Install frontend optional packages and set `MOLECULENS_FULL_STACK=1` before preparing scientific assets and building. `API_INTERNAL_URL` is a **build-time** Next.js rewrite setting; rebuild when the internal API destination changes.

## Compose deployment

From the repository root, on a Docker/network-enabled host:

```powershell
& ./backend/.venv/Scripts/python.exe scripts/generate-deployment-env.py
```

The generator refuses to overwrite `.env`. Set `NEXUS_ALLOWED_ORIGINS` to the real HTTPS origin and `NEXUS_BOOTSTRAP_EMAIL` to the institutional administrator. It generates independent PostgreSQL/Redis/MinIO credentials, storage encryption material, an authenticated application encryption key and an initial administrator password without printing them. Use a managed secret store in shared deployment.

```powershell
docker compose config --quiet
docker compose build
docker compose up -d
docker compose ps
docker compose logs --tail 100 api worker
```

The configuration starts PostgreSQL 17, authenticated Redis 7, MinIO and bucket initialization, an Alembic migration service, FastAPI, a separate durable worker and a standalone Next.js server. Application containers run as unprivileged users. Database, Redis and object-store data use named volumes. The frontend binds to `127.0.0.1:3000`; internal services are not published publicly.

Put a TLS reverse proxy in front of the frontend. For example, a host Caddy deployment can use:

```caddyfile
nexus.example.org {
    reverse_proxy 127.0.0.1:3000
}
```

Production startup requires PostgreSQL, a valid Fernet encryption key, Redis configuration and HTTPS allowed origins. Session cookies are Secure/HttpOnly/SameSite=Strict. Configure proxy body limits, request timeouts and access logging to match institutional policy. API health is `/api/health`; live OpenAPI is `/api/openapi.json`. Protect API documentation at the reverse proxy when required by the organisation.

## Scientific assets and models

The frontend image resolves all connected-profile dependencies, prepares local scientific assets and uses the full profile. If a required package is missing, `verify-connected.mjs` fails the build. Inspect `frontend/public/vendor/status.json` for copied asset status; do not deploy a full scientific profile with blocked assets.

`NEXUS_ENABLE_PUBLIC_DOWNLOADS=true` enables the public importers. This flag is not proof of internet reachability or source availability: every import job records its actual outcome. Review source terms and identities before using benchmark measurements.

Set `NEXUS_SCIENTIFIC_ADAPTER_URL` to a trusted service endpoint. Store the scientific adapter bearer key through administrator settings or the deployment secret configuration. Register a model version, dataset release/hash, applicability, calibration and scaffold/temporal/external validation evidence. A reviewer approves the version, then connection verification confirms the pinned version is ready. [Adapter contracts](api-and-adapters.md) describe the request/response boundary. Model weights, a docking executable path or API credentials alone do not make an endpoint scientifically validated.

## Jobs and monitoring

Run one embedded worker for SQLite development. Set `NEXUS_EMBEDDED_WORKER=false` when separately supervising `python -m app.jobs`. PostgreSQL uses row-lock claims and leases; `NEXUS_JOB_LEASE_SECONDS` and `NEXUS_JOB_MAX_ATTEMPTS` control recovery. A completed orchestration job can contain a scientific `unavailable` output; inspect both states.

Monitor API health, queued/running/failed/retrying jobs, expired leases, Redis failures, object-store errors, public import failures and model provenance-contract failures. Rate limiting fails closed when deployment Redis is unavailable. Current monitoring is health endpoints, application logs, persisted jobs and notifications; an external metrics/alerting stack is not bundled.

## Backups and isolated restoration

Keep `NEXUS_SECRETS_KEY` separately backed up under institutional controls. Backups use a purpose-derived AES-GCM key; losing the key makes them unreadable. MinIO encryption material must also be preserved for the live storage volume.

```powershell
& ./backend/.venv/Scripts/python.exe scripts/backup.py
& ./backend/.venv/Scripts/python.exe scripts/backup.py --restore runtime/backups/<snapshot>.nxb
```

Local backup uses SQLite's snapshot API and copies exactly the immutable object references from that database snapshot. Restoration verifies authentication, database/object sizes and SHA-256, safe extraction paths and SQLite integrity. It writes a new `runtime/backups/restored-*` folder and never switches the running application database.

For Compose PostgreSQL:

```powershell
& ./backend/.venv/Scripts/python.exe scripts/backup.py --docker
& ./backend/.venv/Scripts/python.exe scripts/backup.py --restore runtime/backups/<snapshot>.nxb
```

The resulting restoration contains `database.dump` and verified objects under `object-snapshot/objects`. Quiesce writes during PostgreSQL database/object capture to guarantee a consistent cross-store snapshot. Restore the dump using `pg_restore --exit-on-error --no-owner` into a **new isolated database**, restore objects into an isolated bucket and verify foreign keys, files, provenance, jobs and reports before changing application configuration. PostgreSQL/MinIO restoration has not been executed locally. Extraction currently limits snapshots to 20 GiB uncompressed and 100,000 entries; raise limits only for controlled institutional archives.

Schedule backups externally and periodically test restore into an isolated environment. The application stores retention policy but does not automatically delete scientific records or audit history.

## Upgrade and rollback

Take a verified encrypted snapshot before schema or engine upgrades. Apply Alembic migrations once through the migration service. The initial revision is frozen from 35 ORM tables and 119 indexes; future schema changes require new revisions, not editing the deployed initial revision.

For application rollback, redeploy a known frontend/API image that supports the current schema. For model rollback, keep previous versioned records/artifacts and use the documented release review and routing override flow. Destructive database downgrades are not a substitute for restoration testing. Validate schema and scientific-file compatibility before promoting a restored database.

## Required staging checks

Install and verify the full frontend, RDKit calculations and WebGL geometry; retrieve and curate the EGFR benchmark; run the full browser workflow with role-separated accounts; apply migrations on PostgreSQL; exercise Redis outages, multiple workers, S3 permissions, backup restore and TLS cookies. Test the actual scientific adapter with pinned models and holdout evidence. These checks remain explicit deployment blockers on this host.
