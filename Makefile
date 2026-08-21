api:
	cd apps/api && uv run uvicorn app.main:app --reload --port 8000

web:
	cd apps/web && npm run dev

seed:
	cd apps/api && uv run python -m app.seed

test:
	cd apps/api && uv run pytest tests/ -v -m "not integration"

test-integration:
	cd apps/api && uv run pytest tests/integration/ -v -m integration
