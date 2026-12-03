.PHONY: deploy up update logs status down

# One-command deploy: sets up .env on first run, then starts everything.
deploy:
	./scripts/deploy.sh

# Start or restart the stack with the current .env.
up:
	docker compose up -d

# Pull the latest image (or rebuild from source) and restart.
update:
	./scripts/deploy.sh

logs:
	docker compose logs -f bot

status:
	docker compose ps

down:
	docker compose down
