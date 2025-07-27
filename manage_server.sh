#!/bin/bash
# Mind-Swarm Server Management Script

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

# Default values
PORT=8000
PID_FILE="$HOME/.mind-swarm/server.pid"
LOG_LEVEL="INFO"  # Default log level

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Ensure PID directory exists
mkdir -p "$(dirname "$PID_FILE")"

# Function to check if server is running
is_running() {
    if [ -f "$PID_FILE" ]; then
        PID=$(cat "$PID_FILE")
        if ps -p "$PID" > /dev/null 2>&1; then
            return 0
        else
            # PID file exists but process is not running
            rm -f "$PID_FILE"
        fi
    fi
    return 1
}

# Function to check if port is in use
port_in_use() {
    netstat -tlnp 2>/dev/null | grep -q ":$PORT "
}

# Function to find and kill process using the port
kill_port_process() {
    local process_info=$(netstat -tlnp 2>/dev/null | grep ":$PORT ")
    if [ -n "$process_info" ]; then
        local pid=$(echo "$process_info" | awk '{print $7}' | cut -d'/' -f1)
        if [ -n "$pid" ] && [ "$pid" != "-" ]; then
            echo -e "${YELLOW}Found process $pid using port $PORT, terminating...${NC}"
            kill "$pid" 2>/dev/null || true
            sleep 2
            # Force kill if still running
            if kill -0 "$pid" 2>/dev/null; then
                echo -e "${YELLOW}Force killing process $pid...${NC}"
                kill -9 "$pid" 2>/dev/null || true
            fi
            # Clean up PID file if it matches
            if [ -f "$PID_FILE" ] && [ "$(cat "$PID_FILE")" = "$pid" ]; then
                rm -f "$PID_FILE"
            fi
            return 0
        fi
    fi
    return 1
}

# Function to start the server
start_server() {
    if is_running; then
        echo -e "${YELLOW}Server is already running with PID $(cat "$PID_FILE")${NC}"
        return 1
    fi

    # Check if port is in use by another process
    if port_in_use; then
        echo -e "${YELLOW}Port $PORT is already in use${NC}"
        kill_port_process
        sleep 1
        if port_in_use; then
            echo -e "${RED}✗ Cannot free port $PORT. Please check manually with: netstat -tlnp | grep :$PORT${NC}"
            return 1
        fi
    fi
    echo -e "${GREEN}🧠 Starting Mind-Swarm Server on port $PORT...${NC}"
    if [ "$LOG_LEVEL" = "DEBUG" ]; then
        echo -e "${YELLOW}🐛 Debug logging enabled (very verbose!)${NC}"
    else
        echo -e "${GREEN}📊 Log level: $LOG_LEVEL${NC}"
    fi
    echo "================================"

    # Set PYTHONPATH to include src directory
    export PYTHONPATH="$SCRIPT_DIR/src:$PYTHONPATH"

    # Use venv python if available
    PYTHON_CMD="python3"
    if [ -f "$SCRIPT_DIR/.venv/bin/python3" ]; then
        PYTHON_CMD="$SCRIPT_DIR/.venv/bin/python3"
    fi

    # Set JWT secret if not already set
    if [ -z "$MIND_SWARM_JWT_SECRET" ]; then
        export MIND_SWARM_JWT_SECRET="dev_secret_key_change_in_production_$(date +%s)"
        echo -e "${YELLOW}Using development JWT secret. Set MIND_SWARM_JWT_SECRET for production.${NC}"
    fi
    # Start the server in the background
    # Use run_server.py to avoid sys.modules warning
    # Redirect to both server.log AND structured logs that logview can read
    nohup env MIND_SWARM_JWT_SECRET="$MIND_SWARM_JWT_SECRET" LOG_LEVEL="$LOG_LEVEL" $PYTHON_CMD "$SCRIPT_DIR/run_server.py" --port "$PORT" > server.log 2>&1 &
    SERVER_PID=$!

    # Save PID
    echo $SERVER_PID > "$PID_FILE"

    # Wait a moment to check if it started successfully
    sleep 2

    if is_running; then
        echo -e "${GREEN}✓ Server started successfully with PID $SERVER_PID${NC}"
        echo -e "${GREEN}  WebSocket endpoint: ws://127.0.0.1:$PORT/ws${NC}"
        echo -e "${GREEN}  Health endpoint: http://127.0.0.1:$PORT/health${NC}"
        echo -e "${GREEN}  Root endpoint: http://127.0.0.1:$PORT/${NC}"
        echo -e "${GREEN}  Logs: $SCRIPT_DIR/server.log${NC}"
        return 0
    else
        echo -e "${RED}✗ Server failed to start. Check server.log for details.${NC}"
        return 1
    fi
}

# Function to stop the server
stop_server() {
    if ! is_running; then
        echo -e "${YELLOW}Server is not running${NC}"
        return 1
    fi

    PID=$(cat "$PID_FILE")
    echo -e "${YELLOW}Stopping Mind-Swarm Server (PID: $PID)...${NC}"

    # Try graceful shutdown first
    kill "$PID" 2>/dev/null

    # Wait up to 5 seconds for graceful shutdown
    for i in {1..5}; do
        if ! is_running; then
            echo -e "${GREEN}✓ Server stopped successfully${NC}"
            rm -f "$PID_FILE"
            return 0
        fi
        sleep 1
    done

    # Force kill if still running
    echo -e "${YELLOW}Force stopping server...${NC}"
    kill -9 "$PID" 2>/dev/null
    rm -f "$PID_FILE"
    echo -e "${GREEN}✓ Server stopped${NC}"
    return 0
}

# Function to restart the server
restart_server() {
    echo -e "${YELLOW}Restarting Mind-Swarm Server...${NC}"

    # First try normal stop
    if is_running; then
        stop_server
    else
        echo -e "${YELLOW}Server is not running${NC}"
    fi

    # Also check and kill any process using the port
    if port_in_use; then
        echo -e "${YELLOW}Port $PORT is still in use, cleaning up...${NC}"
        kill_port_process
    fi

    sleep 1
    start_server
}

# Function to show server status
status_server() {
    if is_running; then
        PID=$(cat "$PID_FILE")
        echo -e "${GREEN}● Mind-Swarm Server is running${NC}"
        echo "  PID: $PID"
        echo "  Port: $PORT"
        echo "  WebSocket: ws://127.0.0.1:$PORT/ws"

        # Try to check health endpoint
        if command -v curl >/dev/null 2>&1; then
            if curl -s "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
                echo -e "  Health: ${GREEN}✓ Healthy${NC}"
            else
                echo -e "  Health: ${YELLOW}⚠ Not responding${NC}"
            fi
        fi
    else
        echo -e "${RED}● Mind-Swarm Server is not running${NC}"
    fi
}

# Function to tail the logs
tail_logs() {
    if [ -f "server.log" ]; then
        echo "Tailing server logs (Ctrl+C to stop)..."
        tail -f server.log
    else
        echo -e "${RED}No log file found${NC}"
    fi
}

# Parse command line arguments
COMMAND=""
while [[ $# -gt 0 ]]; do
    case $1 in
        start|stop|restart|status|logs)
            COMMAND="$1"
            shift
            ;;
        --port|-p)
            PORT="$2"
            shift 2
            ;;
        --debug|-d)
            LOG_LEVEL="DEBUG"
            shift
            ;;
        --log-level|-l)
            LOG_LEVEL="$2"
            shift 2
            ;;
        --help|-h)
            echo "Mind-Swarm Server Management Script"
            echo ""
            echo "Usage: $0 [command] [options]"
            echo ""
            echo "Commands:"
            echo "  start    Start the server"
            echo "  stop     Stop the server"
            echo "  restart  Restart the server"
            echo "  status   Show server status"
            echo "  logs     Tail the server logs"
            echo ""
            echo "Options:"
            echo "  --port, -p PORT       Server port (default: 8000)"
            echo "  --debug, -d           Enable debug logging (same as --log-level DEBUG)"
            echo "  --log-level, -l LEVEL Set log level (DEBUG, INFO, WARNING, ERROR)"
            echo "  --help, -h            Show this help message"
            echo ""
            echo "Examples:"
            echo "  $0 start"
            echo "  $0 start --debug"
            echo "  $0 restart --port 8080 --log-level DEBUG"
            echo "  $0 status"
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

# Default to status if no command given
if [ -z "$COMMAND" ]; then
    COMMAND="status"
fi

# Execute the command
case $COMMAND in
    start)
        start_server
        ;;
    stop)
        stop_server
        ;;
    restart)
        restart_server
        ;;
    status)
        status_server
        ;;
    logs)
        tail_logs
        ;;
esac
