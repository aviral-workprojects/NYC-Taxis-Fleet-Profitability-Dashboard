#!/bin/bash

# Taxi Fleet Profitability Dashboard - Setup Script
# This script sets up the entire project structure and dependencies

set -e  # Exit on error

echo "🚕 Taxi Fleet Profitability Dashboard - Setup"
echo "=============================================="
echo ""

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Function to print colored output
print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

# Check if Python is installed
echo "Checking prerequisites..."
if ! command -v python3 &> /dev/null; then
    print_error "Python 3 is not installed. Please install Python 3.9 or higher."
    exit 1
fi
print_success "Python $(python3 --version) found"

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    print_warning "Docker is not installed. Install Docker to use containerized deployment."
else
    print_success "Docker $(docker --version) found"
fi

# Create project structure
echo ""
echo "Creating project structure..."

# Backend directories
mkdir -p backend/{api,agents,services,tasks,models,data/{raw,processed,geojson},logs}
print_success "Backend directories created"

# Frontend directories
mkdir -p frontend/{css,js,assets}
print_success "Frontend directories created"

# Create __init__.py files
touch backend/__init__.py
touch backend/api/__init__.py
touch backend/agents/__init__.py
touch backend/services/__init__.py
touch backend/tasks/__init__.py
print_success "Python package files created"

# Create .gitkeep files for empty directories
touch backend/models/.gitkeep
touch backend/data/raw/.gitkeep
touch backend/data/processed/.gitkeep
touch backend/data/geojson/.gitkeep
touch backend/logs/.gitkeep
print_success "Directory markers created"

# Create .env file if it doesn't exist
echo ""
if [ ! -f .env ]; then
    echo "Creating .env file..."
    cat > .env << EOF
# Taxi Fleet Profitability Dashboard - Environment Variables
REDIS_URL=redis://redis:6379
CELERY_BROKER=redis://redis:6379
CELERY_RESULT_BACKEND=redis://redis:6379
LOG_LEVEL=INFO
ENVIRONMENT=development
DEBUG=false

# Optional: Add your Anthropic API key for AI insights
# ANTHROPIC_API_KEY=sk-ant-api03-...

# Optional: Database connection
# DATABASE_URL=postgresql://user:password@localhost:5432/taxi_fleet
EOF
    print_success ".env file created (configure API keys as needed)"
else
    print_warning ".env file already exists (skipping)"
fi

# Install Python dependencies
echo ""
echo "Installing Python dependencies..."
if [ -f requirements.txt ]; then
    if command -v pip3 &> /dev/null; then
        pip3 install -r requirements.txt
        print_success "Python dependencies installed"
    else
        print_error "pip3 not found. Please install pip3."
        exit 1
    fi
else
    print_warning "requirements.txt not found (skipping)"
fi

# Check if Docker Compose is available
echo ""
if command -v docker-compose &> /dev/null || docker compose version &> /dev/null; then
    echo "Docker Compose is available. You can run:"
    echo ""
    echo "  docker-compose up -d"
    echo ""
    echo "to start all services."
else
    print_warning "Docker Compose not found. Install it for containerized deployment."
fi

# Create a simple test data file
echo ""
echo "Creating sample data..."
python3 << 'PYTHON_SCRIPT'
import pandas as pd
import numpy as np
from pathlib import Path

# Create sample data
np.random.seed(42)
n_samples = 1000

df = pd.DataFrame({
    'pickup_datetime': pd.date_range('2025-01-01', periods=n_samples, freq='5min'),
    'dropoff_datetime': pd.date_range('2025-01-01 00:15:00', periods=n_samples, freq='5min'),
    'fare_amount': np.random.exponential(scale=15, size=n_samples),
    'trip_distance': np.random.exponential(scale=3, size=n_samples),
    'PULocationID': np.random.randint(1, 263, n_samples),
    'DOLocationID': np.random.randint(1, 263, n_samples),
    'tip_amount': np.random.exponential(scale=3, size=n_samples),
    'passenger_count': np.random.randint(1, 5, n_samples)
})

# Save to processed directory
output_dir = Path('backend/data/processed')
output_dir.mkdir(parents=True, exist_ok=True)
df.to_pickle(output_dir / 'cleaned_data_sample.pkl')

print("✓ Sample data created")
PYTHON_SCRIPT

print_success "Sample data created in backend/data/processed/"

# Print setup summary
echo ""
echo "=============================================="
echo "🎉 Setup Complete!"
echo "=============================================="
echo ""
echo "Next steps:"
echo ""
echo "1. Configure your .env file with API keys (optional)"
echo ""
echo "2. Start the application:"
echo ""
echo "   Option A - Using Docker (recommended):"
echo "   $ docker-compose up -d"
echo ""
echo "   Option B - Local development:"
echo "   # Terminal 1 - Start Redis"
echo "   $ redis-server"
echo ""
echo "   # Terminal 2 - Start FastAPI"
echo "   $ cd backend && uvicorn app:app --reload"
echo ""
echo "   # Terminal 3 - Start Celery worker"
echo "   $ celery -A backend.tasks.celery_config worker --loglevel=info"
echo ""
echo "3. Open your browser to: http://localhost:8000"
echo ""
echo "4. Click 'UPDATE MODEL' to test the pipeline"
echo ""
echo "=============================================="
echo ""
echo "For more information, see README.md"
echo ""

# Make the script executable
chmod +x setup.sh 2>/dev/null || true

print_success "Setup script complete!"