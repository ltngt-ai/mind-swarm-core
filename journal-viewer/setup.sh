#!/bin/bash
# Setup script for M-Brain Journal Viewer

echo "Setting up M-Brain Journal Viewer..."

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Check prerequisites
check_command() {
    if ! command -v $1 &> /dev/null; then
        echo -e "${RED}Error: $1 is not installed${NC}"
        return 1
    fi
    return 0
}

echo -e "${YELLOW}Checking prerequisites...${NC}"
PREREQ_MET=true

if ! check_command python3; then
    PREREQ_MET=false
fi

if ! check_command node; then
    PREREQ_MET=false
fi

if ! check_command npm; then
    PREREQ_MET=false
fi

if [ "$PREREQ_MET" = false ]; then
    echo -e "${RED}Please install missing prerequisites before continuing${NC}"
    exit 1
fi

echo -e "${GREEN}Prerequisites check passed!${NC}"

# Setup backend
echo -e "\n${YELLOW}Setting up backend...${NC}"
cd backend

# Create virtual environment if it doesn't exist
if [ ! -d ".venv" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv .venv
fi

# Activate virtual environment
source .venv/bin/activate

# Install backend dependencies
echo "Installing backend dependencies..."
pip install fastapi uvicorn websockets aiofiles

echo -e "${GREEN}Backend setup complete!${NC}"

# Setup frontend
echo -e "\n${YELLOW}Setting up frontend...${NC}"
cd ../frontend

# Install frontend dependencies
echo "Installing frontend dependencies (this may take a few minutes)..."
npm install

echo -e "${GREEN}Frontend setup complete!${NC}"

# Create start script
cd ..
cat > start.sh << 'EOF'
#!/bin/bash
# Start script for M-Brain Journal Viewer

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${YELLOW}Starting M-Brain Journal Viewer...${NC}"

# Start backend in background
echo "Starting backend server on port 8001..."
cd backend
source .venv/bin/activate
python server.py &
BACKEND_PID=$!
cd ..

# Give backend time to start
sleep 2

# Start frontend
echo -e "\n${GREEN}Starting frontend server on port 3000...${NC}"
echo -e "${GREEN}Opening browser to http://localhost:3000${NC}"
cd frontend
npm start &
FRONTEND_PID=$!

# Trap to kill both processes on script exit
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null" EXIT

# Wait for user to stop
echo -e "\n${YELLOW}Journal Viewer is running!${NC}"
echo "Press Ctrl+C to stop both servers..."
wait
EOF

chmod +x start.sh

echo -e "\n${GREEN}Setup complete!${NC}"
echo -e "\nTo start the journal viewer, run:"
echo -e "  ${YELLOW}./start.sh${NC}"
echo -e "\nOr start servers individually:"
echo -e "  Backend:  ${YELLOW}cd backend && source .venv/bin/activate && python server.py${NC}"
echo -e "  Frontend: ${YELLOW}cd frontend && npm start${NC}"
