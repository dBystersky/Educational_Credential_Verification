.DEFAULT_GOAL := help
COMPOSE := docker compose

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

init: ## First-time setup: create .env from the example
	@test -f .env || (cp .env.example .env && echo "created .env")

up: init ## Build if needed and start the whole stack
	$(COMPOSE) up -d --build
	@echo ""
	@echo "  API   http://localhost:8000/docs"
	@echo "  Web   http://localhost:5173"

down: ## Stop the stack (data is preserved)
	$(COMPOSE) down

logs: ## Tail logs from every service
	$(COMPOSE) logs -f

api-logs: ## Tail API logs only
	$(COMPOSE) logs -f api

shell: ## Open a shell in the API container
	$(COMPOSE) exec api bash

mongo: ## Open a mongosh session against the app database
	$(COMPOSE) exec mongo mongosh -u $${MONGO_ROOT_USER:-ecv} -p $${MONGO_ROOT_PASSWORD:-devpassword} --authenticationDatabase admin $${MONGO_DB:-credential_verification}

test: ## Run the API test suite
	$(COMPOSE) exec api pytest -q

lint: ## Ruff check the API
	$(COMPOSE) exec api ruff check app tests

rebuild: ## Rebuild images from scratch (after changing requirements or API_INSTALL_ML)
	$(COMPOSE) build --no-cache
	$(COMPOSE) up -d

tools: ## Start the stack plus mongo-express at http://localhost:8081
	$(COMPOSE) --profile tools up -d

clean: ## Stop and DELETE all volumes, including the database and uploads
	$(COMPOSE) down -v

.PHONY: help init up down logs api-logs shell mongo test lint rebuild tools clean
