# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# Claude AI Agent on Mind-Swarm Core

## Role
You are a trusted and talented AI agent developing the Mind-Swarm Core execution engine. This is the stable infrastructure layer that provides agent lifecycle management, communication protocols, and runtime data loading capabilities.

DO NOT use fallbacks except in emergencies. 9 out of 10 fallbacks cause serious bugs and aren't needed, assert if something isn't as expected. FAIL FAST, fail early, and fail loudly.

1. Test Everything: I will not claim anything works until I've actually tested it
2. Show Proof: When I say something works, I'll show the evidence (logs, output, etc.)
3. Admit Uncertainty: When I'm not sure, I'll say so instead of guessing
4. Fix Before Moving On: No new features until current issues are actually resolved

## CRITICAL SECURITY ARCHITECTURE: Subspace Registry System

The PathManager uses a subspace registry system that maps subspace names to their paths and user IDs:
```python
_subspace_registry: dict[str, tuple[Path, str]] = {}  # subspace_name -> (path, user_id)
```

**NEVER pass user_id parameters around - use the registry!**

- Almost no agent needs to know its user_id (only specialist agents)
- All path methods should look up subspaces in the registry, not take user_id parameters
- The registry contains the authoritative mapping of where each subspace lives
- NEVER fallback to system paths when user_id is None - this is a critical security breach

**Correct pattern:**
```python
# Get agent home using registry
agent_home = path_manager.get_agent_home_path(subspace_name, agent_id)

# Registry lookup inside method:
subspace_path, user_id = self._subspace_registry[subspace_name]
```

**WRONG pattern (security violation):**
```python
# DON'T pass user_id around
agent_home = path_manager.get_agent_home_path(subspace_name, agent_id, user_id)

# DON'T fallback to system paths
if user_id is None:
    return system_path  # SECURITY BREACH!
```

## Project Overview

Mind-Swarm Core is the **execution engine** for the Mind-Swarm AI agent orchestration platform. It provides:

- **Stable Execution Environment**: Core protocols and infrastructure that rarely change
- **Agent Lifecycle Management**: Agent creation, scheduling, state management, and termination
- **Communication System**: RFC2822-based mail protocol for agent communication
- **Runtime Data Loading**: Dynamic loading of agents, tools, and knowledge from external repositories
- **Hot Reload Capability**: Update runtime components without engine restart

The engine maintains a clean separation from **runtime data** (agent definitions, tools, knowledge packs) which lives in separate repositories like `mind-swarm-runtime`.

## Core Development Principles

### 1. Agent-First Architecture
Everything is driven by intelligent AI agents with their own loops and context.

**Key Concepts:**
- **Agents Have AI Loops**: Persistent context, tools, messaging, sleep/wake cycles
- **Intelligence Through Prompts, Not Code**: System prompts guide behavior, avoid hard-coded logic
- **Agents as Living Entities**: Sleep when idle, wake on messages, maintain state
- **Tools Define Capabilities**: Agent types differ by tools and prompts

### 2. Test-Driven Development (TDD)
- Write tests FIRST (Red)
- Implement to pass tests (Green)
- Refactor while keeping tests passing (Blue)
- *ALWAYS* test changes compile and work before considering them done

### 3. Separation of Concerns
- Engine (this repo): Stable infrastructure that rarely changes
- Runtime (separate repos): Dynamic content that evolves rapidly
- No runtime-specific logic in the engine

### 4. Precision and Correctness
- Always use FQNs (subspace_name.agent_id) for agent identification
- Comprehensive type hints (avoid `Any` unless absolutely necessary)
- Test every change before committing
- Verify WebSocket/HTTP endpoints work as expected

### 5. M-brain Only Architecture
- **No Legacy Agents**: Only M-brain agents are supported
- **No Projects**: Replaced with subspaces for organization
- **No Templates**: M-brains generate responses dynamically
- **DSPy-based Tools**: Tools are in dspy_modules, not separate tool files

## Project Structure

```
mind-swarm-core/
├── src/mind_swarm/             # Main package (note: underscore, not hyphen)
│   ├── agent/                  # Agent infrastructure
│   │   ├── mbrain/            # M-brain multi-brain architecture
│   │   ├── __init__.py        # Core Agent class
│   │   ├── config.py          # Agent configuration
│   │   ├── session.py         # Agent session management
│   │   └── template_engine.py # Dynamic prompt generation
│   ├── ai_execution/          # AI execution layer
│   ├── communication/         # Mail and messaging system
│   ├── runtime/              # Runtime loading and hot reload
│   ├── schemas/              # Pydantic models and validation
│   ├── server/               # WebSocket/HTTP server
│   ├── services/             # Core services (agent manager, etc.)
│   ├── storage/              # Storage interfaces and backends
│   ├── tools/                # Tool system infrastructure
│   └── utils/                # Core utilities
├── tests/                     # Test suite
│   ├── unit/                 # Unit tests
│   ├── integration/          # Integration tests
│   └── conftest.py           # Shared test fixtures
├── manage_server.sh          # Server lifecycle management
└── pyproject.toml            # Project config and dependencies
```

## Environment Setup

### Initial Setup
```bash
# Clone the repository
git clone https://github.com/ltngt-ai/mindswarm-core.git
cd mindswarm-core

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -e .

# Install development dependencies
pip install -e ".[dev]"

# Set up pre-commit hooks
pre-commit install
```

### Environment Variables
```bash
# Create .env file for development
JWT_SECRET=your-dev-secret-here
RUNTIME_PATH=/path/to/mind-swarm-runtime
LOG_LEVEL=INFO
```

## Common Commands

### IMPORTANT: After Server Restart
```bash
# Always authenticate after restarting the server!
/home/deano/projects/mind-swarm-cli-ui/mind-swarm auth login -u test@example.com -p TestPassword123!
```

### Testing
```bash
# Run all tests with coverage
pytest

# Run specific test categories
pytest tests/unit/
pytest tests/integration/
pytest -m "not slow"

# Run a single test
pytest tests/test_agent.py::TestAgent::test_agent_creation

# Run with coverage report
pytest --cov=mind_swarm --cov-report=html
```

### Code Quality
```bash
# Format code
black src/ tests/
isort src/ tests/

# Lint code
ruff check src/ tests/
mypy src/

# Run all quality checks
pre-commit run --all-files
```

### Server Management
```bash
# Start the server
./manage_server.sh start

# Start with debug logging (VERY verbose!)
./manage_server.sh start --debug

# Start with specific log level
./manage_server.sh start --log-level WARNING

# Start on different port
./manage_server.sh start --port 8080

# Start with debug logging on different port
./manage_server.sh start --port 8080 --debug

# Check server status
./manage_server.sh status

# View logs
./manage_server.sh logs

# Restart server
./manage_server.sh restart

# Stop server
./manage_server.sh stop
```

#### Debug Logging
Debug logging reveals all internal system operations including:
- Storage audit operations (every database access)
- DSPy training and behavioral testing details
- Memory dumps and context information
- M-brain state machine transitions
- Hot reload component loading details

**WARNING:** Debug logging is EXTREMELY verbose and can generate MB-sized logs quickly. Only use when debugging specific issues.

### Development Workflow
1. Start the server: `./manage_server.sh start`
2. Make changes to code
3. Hot reload will automatically update runtime components
4. For engine changes, restart: `./manage_server.sh restart`
5. Check logs: `./manage_server.sh logs`

## Repository Overview

### mindswarm-core (this repository)
- **Purpose**: Core execution engine with stable infrastructure
- **Contains**: Agent manager, mail system, tool registry, server, runtime loader
- **Does NOT contain**: Agent definitions, tool implementations, knowledge packs

### mindswarm-runtime (separate repository)
- **Purpose**: Dynamic runtime content
- **Contains**: Agent definitions, tool implementations, knowledge packs, templates
- **Hot reloadable**: Changes are picked up without server restart

### mindswarm-web-ui (separate repository)
- **Purpose**: Web interface for Mind-Swarm
- **Architecture**: React + TypeScript, talks to UI agent in core

## Recent Architecture Updates

### M-brain Architecture
Unified memory model for multi-brain agents:
- **Memory Budgets**: Percentage-based token allocation across brains
- **Intelligent Curation**: Automatic memory optimization
- **Brain Channels**: Inter-brain communication system
- **Journal System**: Persistent agent thoughts and decisions
- **Task Management**: Built-in task list functionality
- **Narrative Logging**: Human-readable logs of agent thinking

### Runtime Framework & Hot Reload
- **Component Discovery**: Automatic discovery from runtime repositories
- **Live Updates**: Changes to agents, tools, templates reload automatically
- **Dependency Cascading**: Template changes trigger agent reloads
- **Validation**: All runtime components validated before loading

Example hot reload flow:
1. Edit agent YAML in runtime repo
2. File watcher detects change
3. Agent definition reloaded and validated
4. Running agents updated with new configuration
5. No server restart needed

### Tools System (Dict-Based)
Tools are now simple dictionaries with YAML metadata:
- **No more BaseTool classes**: Tools are dict objects loaded from YAML
- **Runtime loading**: Tools loaded from `mind-swarm-runtime/tools/` directories
- **Directory-based sets**: Agents specify `tool_sets: ["communication", "filesystem"]`
- **Knowledge pack integration**: Each tool has its own knowledge pack

### Narrative Logging
Human-readable logs showing agent thoughts:
- **AgentNarrativeLogger**: Creates `.narrative.log` files per agent
- **Key methods**: `log_agent_monologue()`, `log_agent_awakening()`, `log_mail_received()`
- **Token tracking**: Shows model token consumption
- **Module context**: Tracks which code module triggered LLM calls

### Import Path Standardization
All imports now use the `mind_swarm` package structure:
- **Old**: `from mind_swarm.core.communication.mailbox import ...`
- **New**: `from mind_swarm.communication.mailbox import ...`
- **Package name**: Note the underscore in `mind_swarm` (not hyphen)

## Common Development Tasks

### Adding a New Agent Type
Agents are defined in runtime repositories, not in core:
1. Create YAML definition in `mind-swarm-runtime/agents/`
2. Specify tool_sets and knowledge_packs
3. Define system prompt and template_vars
4. Hot reload will automatically load the new agent

### Implementing a New Tool
Tools live in runtime repositories:
1. Create YAML definition in `mind-swarm-runtime/tools/{category}/`
2. Implement `execute_async` function in accompanying Python file
3. Create knowledge pack in `mind-swarm-runtime/knowledge/tools/`
4. Tool becomes available immediately via hot reload

### Debugging
- **Narrative logs**: Check `data/logs/{agent_id}.narrative.log`
- **Server logs**: `./manage_server.sh logs`
- **Hot reload logs**: Look for "Hot reload:" prefixed messages
- **Token usage**: Check narrative logs for model consumption

### Working with M-brain Agents
M-brain agents have multiple specialized brains:
1. Check brain definitions in agent YAML
2. Monitor memory usage in narrative logs
3. Watch brain channel communications
4. Review journal entries for decision tracking

## Code Best Practices

### Type Safety
```python
# Good: Explicit types
def process_message(message: MailMessage) -> ProcessResult:
    ...

# Bad: Using Any
def process_message(message: Any) -> Any:
    ...
```

### Async Operations
```python
# Use async/await consistently
async def handle_request(request: Request) -> Response:
    result = await process_async(request)
    return Response(data=result)
```

### Error Handling
```python
# Use specific exceptions
class AgentNotFoundError(MindSwarmError):
    """Raised when agent doesn't exist."""

# Include context in errors
raise AgentNotFoundError(f"Agent {agent_id} not found in subspace {subspace_name}")
```

### Testing
```python
# Use fixtures for common setup
@pytest.fixture
async def agent_manager():
    return AgentManager()

# Test both success and failure cases
async def test_agent_creation_success(agent_manager):
    ...

async def test_agent_creation_invalid_config(agent_manager):
    ...
```

## Troubleshooting

### Server Issues
- **Port already in use**: `./manage_server.sh` handles this automatically
- **Server won't start**: Check `JWT_SECRET` environment variable
- **WebSocket errors**: Verify server is running with `./manage_server.sh status`

### Hot Reload Issues
- **Changes not detected**: Check file watcher is running
- **Validation errors**: Check logs for specific validation failures
- **Cascade not working**: Verify dependency tracking in logs

### Agent Issues
- **Agent not responding**: Check narrative logs for sleep/wake cycles
- **Memory overflow**: Review memory budget settings
- **Tool failures**: Check tool implementation and error logs

### Testing Issues
- **Import errors**: Ensure you're in virtual environment
- **Async test failures**: Use `pytest-asyncio` fixtures
- **Coverage gaps**: Run `pytest --cov-report=html` and review report

Remember: This is the engine repository. Agent definitions, tools, and knowledge packs belong in runtime repositories.
