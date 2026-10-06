db:
	@cls
	@docker compose exec db sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

alembic-upgrade:
	@docker compose exec api alembic upgrade head

alembic-downgrade:
	@docker compose exec api alembic downgrade -1

alembic-revision:
	@if "$(name)"=="" (echo Usage: make alembic-revision name="revision-name" & exit /b 1)
	@docker compose exec api alembic revision --autogenerate -m "$(name)"

up:
	@docker compose up --build -d

up-api:
	@docker compose up api --build -d

up-front:
	@docker compose up frontend --build -d

logs:
	@docker compose logs -f

log-api:
	@docker compose logs api -f

log-nginx:
	@docker compose logs nginx -f

log-front:
	@docker compose logs frontend -f

log-db:
	@docker compose logs db -f

log-redis:
	@docker compose logs redis -f

test-db:
	@docker compose exec db sh -c 'createdb -U "$$POSTGRES_USER" budget_test 2>/dev/null && echo "budget_test created" || echo "budget_test already exists"'

test:
	@.venv\Scripts\python -m pytest $(args)

perf-db:
	@docker compose exec db sh -c 'createdb -U "$$POSTGRES_USER" budget_perf 2>/dev/null && echo "budget_perf created" || echo "budget_perf already exists"'

perf:
	@.venv\Scripts\python -m scripts.perf $(args)

worker-call:
	@if "$(task)"=="" (echo Usage: make worker-call task="task-name" & exit /b 1)
	@docker compose exec worker celery -A app.worker.celery_app call $(task)

worker-dispatch:
	@docker compose exec worker celery -A app.worker.celery_app call recurrences.dispatch_due
