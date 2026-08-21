#!/bin/bash
# BrandStack Studio - Development Runner

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}Starting BrandStack Studio in development mode...${NC}"

# Load .env if it exists
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
    echo -e "${YELLOW}Loaded .env${NC}"
fi

# Check if --check flag is passed
if [ "$1" == "--check" ]; then
    echo -e "${YELLOW}Checking if servers are running...${NC}"
    
    # Check backend
    if curl -s http://localhost:9876/health > /dev/null 2>&1; then
        echo -e "${GREEN}Backend (http://localhost:9876) is running${NC}"
    else
        echo -e "${RED}Backend (http://localhost:9876) is NOT running${NC}"
    fi
    
    # Check frontend
    if curl -s http://localhost:4567 > /dev/null 2>&1; then
        echo -e "${GREEN}Frontend (http://localhost:4567) is running${NC}"
    else
        echo -e "${RED}Frontend (http://localhost:4567) is NOT running${NC}"
    fi

    # Check Hermes sidecar
    if [ "$HERMES_ENABLED" == "true" ]; then
        if docker exec hermes-sidecar hermes --version > /dev/null 2>&1; then
            echo -e "${GREEN}Hermes sidecar is running${NC}"
        else
            echo -e "${YELLOW}Hermes sidecar is NOT running (HERMES_ENABLED=true but container unavailable)${NC}"
        fi
    fi
    exit 0
fi

# Kill any existing processes on our ports
for port in 9876 4567; do
    pids=$(lsof -ti :$port 2>/dev/null || true)
    if [ -n "$pids" ]; then
        echo -e "${YELLOW}Killing existing process(es) on port $port...${NC}"
        echo "$pids" | xargs kill -9 2>/dev/null || true
        sleep 1
    fi
done

# Setup backend
echo -e "${YELLOW}Setting up backend...${NC}"
cd apps/api

# Create virtual environment if it doesn't exist
if [ ! -d ".venv" ]; then
    echo "Creating Python virtual environment with uv..."
    uv venv .venv
fi

# Sync dependencies
echo "Syncing Python dependencies with uv..."
uv sync --extra dev --quiet

# Activate virtual environment
source .venv/bin/activate

# Seed database (idempotent — adds provider keys from env if missing)
echo "Running seed..."
python -m app.seed

# Start backend in background
echo -e "${GREEN}Starting backend server on http://localhost:9876${NC}"
uvicorn app.main:app --reload --port 9876 --log-level warning &
BACKEND_PID=$!

cd ../..

# Setup frontend
echo -e "${YELLOW}Setting up frontend...${NC}"
cd apps/web

# Install dependencies if needed
if [ ! -d "node_modules" ]; then
    echo "Installing Node dependencies..."
    pnpm install
fi

# Start frontend in background
echo -e "${GREEN}Starting frontend server on http://localhost:4567${NC}"
pnpm dev &
FRONTEND_PID=$!

cd ../..

echo ""
echo -e "${GREEN}BrandStack Studio is running!${NC}"
echo -e "  Backend:  ${YELLOW}http://localhost:9876${NC}"
echo -e "  Frontend: ${YELLOW}http://localhost:4567${NC}"
echo -e "  API Docs: ${YELLOW}http://localhost:9876/docs${NC}"
if [ "$HERMES_ENABLED" == "true" ]; then
    echo -e "  Hermes:   ${YELLOW}sidecar container${NC}"
fi
echo ""
echo "Press Ctrl+C to stop both servers"

# Wait for both processes
trap "echo ''; echo 'Stopping servers...'; kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit 0" INT
wait
