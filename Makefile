db:
	@cls
	@docker compose exec db sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

alembic-upgrade:
	@docker compose exec api alembic upgrade head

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
