# Implementation notes

Source: `backend/app/services/scoring_service.py`, `pair_analysis_service.py`, `xau_scoring.py`, `api/routes/pairs.py`, `api/routes/currency.py`, plus the Phase 1 architecture blueprint.

Preserved pure rules: currency component weights (CB 50%, Macro 35%, COT 15%); missing-COT renormalization (0.50 + 0.35); bias thresholds; pair divergence threshold 5; conviction mapping; XAU formula (real yield 20 points per 1% deviation from 2.0, USD inverse 0.5, gold COT 0.4).

Important change: Scoring does not query Macro/CB/COT databases. It consumes domain events and stores local component snapshots. COT's current flat event contract and Macro/CB envelope contracts are both accepted. Event idempotency is persisted.

Pair-analysis orchestration invokes the existing Gemini service contract through Dapr (`internal/v1/analyze/pair` and `internal/v1/analyze/xau`) and caches the generated analysis with the monolith's 1.0-point regeneration threshold. The current Macro event v1 contract contains macro scores and `real_yield_10y`, but not raw CPI/GDP/unemployment values; those fields therefore remain unavailable to the pair-analysis prompt until the Macro event contract is deliberately expanded or a supported read API is added. Scoring never queries Macro/CB/COT databases directly.

Schema is proposed from source read/write contracts, not verified against live Supabase DDL. Do not migrate production until table definitions, historical data and constraints are compared. Event subscription topic names must be checked against the platform Dapr component and producer repositories. Dapr CloudEvent wrapping and the flat COT event contract are handled by the consumer. Async database consumer integration tests are included but skipped in this build environment because `aiosqlite` is unavailable; CI installs it.
