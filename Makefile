.PHONY: help setup install start stop restart logs clean test

# Default target
help:
	@echo "🚕 Taxi Fleet Profitability Dashboard - Commands"
	@echo ""
	@echo "Setup & Installation:"
	@echo "  make setup        - Run initial setup script"
	@echo "  make install      - Install Python dependencies"
	@echo ""
	@echo "Docker Commands:"
	@echo "  make start        - Start all services with Docker"
	@echo "  make stop         - Stop all services"
	@echo "  make restart      - Restart all services"
	@echo "  make logs         - View logs (follow mode)"
	@echo "  make logs-backend - View backend logs only"
	@echo "  make logs-celery  - View Celery worker logs"
	@echo "  make ps           - Show running containers"
	@echo ""
	@echo "Development Commands:"
	@echo "  make dev          - Start services for local development"
	@echo "  make dev-backend  - Start FastAPI backend only"
	@echo "  make dev-celery   - Start Celery worker only"
	@echo "  make dev-flower   - Start Flower monitoring UI"
	@echo ""
	@echo "Maintenance:"
	@echo "  make clean        - Clean up cache and temp files"
	@echo "  make clean-data   - Remove processed data files"
	@echo "  make clean-models - Remove trained models"
	@echo "  make reset        - Full reset (stop, clean, remove volumes)"
	@echo ""
	@echo "Monitoring:"
	@echo "  make monitor      - Open monitoring dashboards"
	@echo "  make redis-cli    - Connect to Redis CLI"
	@echo ""
	@echo "Testing:"
	@echo "  make test         - Run all tests"
	@echo "  make test-agents  - Test individual agents"
	@echo ""

# Setup and Installation
setup:
	@echo "Running setup script..."
	@chmod +x setup.sh
	@./setup.sh

install:
	@echo "Installing Python dependencies..."
	@pip install -r requirements.txt

# Docker Commands
start:
	@echo "Starting all services..."
	@docker-compose up -d
	@echo ""
	@echo "✓ Services started!"
	@echo "Dashboard: http://localhost:8000"
	@echo "Flower: http://localhost:5555"
	@echo ""
	@docker-compose ps

stop:
	@echo "Stopping all services..."
	@docker-compose down

restart:
	@echo "Restarting all services..."
	@docker-compose restart
	@docker-compose ps

logs:
	@docker-compose logs -f

logs-backend:
	@docker-compose logs -f backend

logs-celery:
	@docker-compose logs -f celery-worker

ps:
	@docker-compose ps

# Development Commands
dev:
	@echo "Starting local development..."
	@echo "Make sure Redis is running: redis-server"
	@echo ""
	@echo "Starting services in separate terminals..."
	@echo "Backend: make dev-backend"
	@echo "Celery: make dev-celery"
	@echo "Flower: make dev-flower"

dev-backend:
	@echo "Starting FastAPI backend..."
	cd backend && uvicorn app:app --reload --host 0.0.0.0 --port 8000

dev-celery:
	@echo "Starting Celery worker..."
	celery -A backend.tasks.celery_config worker --loglevel=info --concurrency=2

dev-flower:
	@echo "Starting Flower monitoring UI..."
	celery -A backend.tasks.celery_config flower --port=5555

# Maintenance
clean:
	@echo "Cleaning up cache and temporary files..."
	@find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	@find . -type f -name "*.pyc" -delete
	@find . -type f -name "*.pyo" -delete
	@find . -type f -name "*.log" -delete
	@find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	@find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	@rm -rf .coverage htmlcov/ 2>/dev/null || true
	@echo "✓ Cleanup complete"

clean-data:
	@echo "Removing processed data files..."
	@rm -f backend/data/processed/*.pkl
	@rm -f backend/data/processed/*.parquet
	@rm -f backend/data/raw/*.parquet
	@echo "✓ Data files removed"

clean-models:
	@echo "Removing trained models..."
	@rm -f backend/models/*.pkl
	@rm -f backend/models/*.json
	@echo "✓ Model files removed"

reset: stop clean clean-data clean-models
	@echo "Performing full reset..."
	@docker-compose down -v
	@echo "✓ Full reset complete"

# Monitoring
monitor:
	@echo "Opening monitoring dashboards..."
	@open http://localhost:8000 2>/dev/null || xdg-open http://localhost:8000 2>/dev/null || echo "Dashboard: http://localhost:8000"
	@open http://localhost:5555 2>/dev/null || xdg-open http://localhost:5555 2>/dev/null || echo "Flower: http://localhost:5555"

redis-cli:
	@docker-compose exec redis redis-cli

# Testing
test:
	@echo "Running tests..."
	@pytest tests/ -v --cov=backend --cov-report=html

test-agents:
	@echo "Testing individual agents..."
	@python -m backend.agents.scraper_agent
	@python -m backend.agents.cleaning_agent
	@python -m backend.agents.feature_agent
	@python -m backend.agents.training_agent
	@python -m backend.agents.validation_agent
	@python -m backend.agents.insight_agent

# Database (if using PostgreSQL)
db-migrate:
	@echo "Running database migrations..."
	@alembic upgrade head

db-rollback:
	@echo "Rolling back last migration..."
	@alembic downgrade -1

# Production deployment
deploy-build:
	@echo "Building production images..."
	@docker-compose -f docker-compose.prod.yml build

deploy-up:
	@echo "Starting production deployment..."
	@docker-compose -f docker-compose.prod.yml up -d

# Health check
health:
	@echo "Checking service health..."
	@curl -s http://localhost:8000/api/dashboard > /dev/null && echo "✓ Backend: OK" || echo "✗ Backend: DOWN"
	@docker-compose exec redis redis-cli ping > /dev/null && echo "✓ Redis: OK" || echo "✗ Redis: DOWN"

# Quick commands
up: start
down: stop
rebuild: stop
	@docker-compose up -d --build