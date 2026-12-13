# tbd-scoring-service

Consumes Macro, Central Bank and COT domain events; owns composite currency, pair and XAU scores plus pair analysis orchestration/persistence.

## Local development

- Python 3.12+
- Copy `.env.example` to `.env` and set `DATABASE_URL`.
- Install `pip install -r requirements-dev.txt`.
- Apply schema with `alembic upgrade head` after reviewing the migration.
- Run `uvicorn app.main:app --reload`.
- Run tests with `pytest -q`.

## Security and deployment

Keycloak JWT signature, issuer, audience and expiry are validated in-service. Development bypass is limited to `APP_ENV=development|test` with `AUTH_ENABLED=false`. Production requires OIDC configuration. Dapr/Kafka is configured separately from app code. No Kustomize manifests are stored here; platform infrastructure owns deployment overlays.

## Database warning

The source archive did not include Supabase DDL or migrations. This service migration is a proposed service-owned schema inferred from observed application behavior. Compare it with live table definitions and data before applying it or migrating production records.
