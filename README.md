# Mind-Swarm Core - AI Agent Execution Engine

Mind-Swarm Core is the stable execution engine for the Mind-Swarm AI A-Life platform. It provides the foundational infrastructure for agent lifecycle management, communication protocols, and runtime data loading.

Each agent AKA Cyber lives in the shared Mind-Awarm environment, this is a standard Unix filesystem. Cybers are Linux process using LLM to run a continous cognition simulation of the world.

In the Mind-Swarm, than move, read and mutate the world using python. Python also allows them to mutate there own context.

Bio-feedback is feed into the LLM context in real-time, providing drives as various things change in them or the world.

## Overview

Mind-Swarm Core implements the **agent-first architecture** where everything is driven by intelligent AI agents with their own loops and context. This engine provides:

- **Stable Execution Environment**: Core protocols and infrastructure
- **Agent Lifecycle Management**: Agent creation, scheduling, and termination
- **Communication System**: RFC2822-based mail protocol for agent communication
- **Runtime Data Loading**: Dynamic loading of agents, tools, and knowledge from external repositories
- **Hot Reload Capability**: Update runtime components without engine restart

## Architecture

Mind-Swarm Core follows a clean separation between **engine** (stable infrastructure) and **runtime data** (dynamic content):

```
┌─────────────────────┐    ┌──────────────────────┐
│   Mind-Swarm Core    │    │  Mind-Swarm Runtime   │
│   (Engine)          │◄──►│  (Dynamic Data)      │
├─────────────────────┤    ├──────────────────────┤
│ • Agent Manager     │    │ • Agent Definitions  │
│ • Mail System       │    │ • Tool Implementations│
│ • Tool Registry     │    │ • Knowledge Packs    │
│ • Server            │    │ • Templates          │
│ • Authentication    │    │ • Configurations     │
└─────────────────────┘    └──────────────────────┘
```

## Prerequisites

### System Requirements

- Python 3.10 or higher
- Bubblewrap (for agent sandboxing)
  - Ubuntu/Debian: `sudo apt-get install bubblewrap`
  - Fedora/RHEL: `sudo dnf install bubblewrap`
  - macOS: Sandboxing not yet supported (agents run without isolation)

### Python Requirements

The project uses modern Python features and requires Python 3.10+. All Python dependencies are managed through `pyproject.toml`.

## Quick Start

### Installation

```bash
# Clone the repository
git clone https://github.com/ltngt-ai/mindswarm-core.git
cd mindswarm-core

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -e .
```

### Server Management

```bash
# Start the server
./manage_server.sh start

# Check server status
./manage_server.sh status

# View logs
./manage_server.sh logs

# Restart server
./manage_server.sh restart

# Stop server
./manage_server.sh stop

# Start on different port
./manage_server.sh start --port 8080
```

The `manage_server.sh` script provides full server lifecycle management with PID tracking, health checks, and log management.

### Development Setup

```bash
# Install development dependencies
pip install -e ".[dev]"

# Set up pre-commit hooks
pre-commit install

# Run tests
pytest

# Run with coverage
pytest --cov=mindswarm --cov-report=html
```

## Core Components

### `/src/mindswarm/core/`
Core infrastructure including:
- **Communication**: RFC2822 mail system for agent communication
- **Logging**: Structured logging and narrative systems
- **Exceptions**: Core exception handling

### `/src/mindswarm/server/`
WebSocket server infrastructure:
- **FastAPI Server**: WebSocket and HTTP API server
- **Authentication**: Auth middleware and routing
- **Message Models**: Core message and event models

### `/src/mindswarm/services/`
Core service infrastructure:
- **Agent Manager**: Agent lifecycle and state management
- **Service Registry**: Dependency injection and service discovery
- **Event System**: Event handling and notifications

### `/src/mindswarm/tools/`
Tool system infrastructure:
- **Base Classes**: Tool interfaces and base implementations
- **Registry**: Tool discovery and loading
- **Context**: Tool execution context management

### `/src/mindswarm/runtime/`
Runtime data loading system:
- **Discovery**: Component discovery from runtime repositories
- **Loading**: Dynamic loading of runtime implementations
- **Validation**: Runtime component validation
- **Hot Reload**: Hot reload mechanisms

### `/src/mindswarm/storage/`
Storage interfaces and abstractions for persistent data.

### `/src/mindswarm/schemas/`
Pydantic models and validation schemas for all core data structures.

### `/src/mindswarm/auth/`
Authentication and authorization infrastructure.

### `/src/mindswarm/utils/`
Core utilities and helper functions.

## Runtime Data Integration

Mind-Swarm Core is designed to work with external runtime repositories containing:

- **Agent Definitions**: YAML files defining agent capabilities and behavior
- **Tool Implementations**: Python modules implementing specific tools
- **Knowledge Packs**: Structured knowledge for agent specialization
- **Templates**: Jinja2 templates for dynamic content generation
- **Configurations**: Environment and deployment configurations

See the [Mind-Swarm Runtime](https://github.com/ltngt-ai/mindswarm-runtime) repository for runtime data structure.

## Configuration

Mind-Swarm Core uses a hierarchical configuration system:

```yaml
# Basic configuration
server:
  host: "localhost"
  port: 8000

runtime:
  repositories:
    - path: "/path/to/mindswarm-runtime"
      priority: 0
    - path: "/path/to/custom-runtime"
      priority: 1

logging:
  level: "INFO"
  structured: true
```

## Development

### Project Structure

```
mindswarm-core/
├── src/mindswarm/          # Main package
│   ├── core/              # Core infrastructure
│   ├── server/            # Server components
│   ├── services/          # Service infrastructure
│   ├── tools/             # Tool system
│   ├── runtime/           # Runtime loading
│   ├── storage/           # Storage interfaces
│   ├── schemas/           # Data models
│   ├── auth/              # Authentication
│   └── utils/             # Utilities
├── tests/                  # Test suite
│   ├── unit/              # Unit tests
│   ├── integration/       # Integration tests
│   └── e2e/               # End-to-end tests
├── docs/                  # Documentation
└── pyproject.toml         # Project configuration and dependencies
```

### Testing

```bash
# Run all tests
pytest

# Run specific test categories
pytest tests/unit/
pytest tests/integration/
pytest -m "not slow"

# Run with coverage
pytest --cov=mindswarm --cov-report=html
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

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes following the code style guidelines
4. Add tests for your changes
5. Ensure all tests pass (`pytest`)
6. Commit your changes (`git commit -m 'Add amazing feature'`)
7. Push to the branch (`git push origin feature/amazing-feature`)
8. Open a Pull Request

### Development Guidelines

- Follow the **agent-first architecture** principles
- Maintain separation between engine and runtime concerns
- Write comprehensive tests for all new functionality
- Update documentation for API changes
- Ensure backward compatibility for stable interfaces

## Architecture Principles

### 1. Agent-First Design
Everything is driven by intelligent AI agents with their own loops and context. The engine provides infrastructure, agents provide intelligence.

### 2. Separation of Concerns
Clean separation between:
- **Engine**: Stable execution infrastructure
- **Runtime**: Dynamic content and implementations

### 3. Interface Stability
Engine interfaces remain stable while runtime implementations can evolve rapidly.

### 4. Hot Reload Capability
Runtime components can be updated without engine restart, enabling continuous improvement.

### 5. Security by Design
All runtime modifications go through validation and security checks.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Links

- [Documentation](https://docs.mindswarm.ai/core)
- [Mind-Swarm Runtime](https://github.com/ltngt-ai/mindswarm-runtime)
- [Issue Tracker](https://github.com/ltngt-ai/mindswarm-core/issues)
- [Changelog](CHANGELOG.md)

## Support

For support and questions:
- Create an issue on GitHub
- Join our Discord community
- Email: support@ltngt.ai
