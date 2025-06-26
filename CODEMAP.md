# MindSwarm Core - Repository Code Map

## Overview
MindSwarm Core is the stable execution engine for the MindSwarm AI agent orchestration platform. It provides the foundational infrastructure for agent lifecycle management, communication protocols, and runtime data loading.

**Version**: 0.1.0 (Alpha)  
**Python**: 3.10+

### Core Architecture
MindSwarm Core implements a clean separation between:
- **Engine**: Stable execution infrastructure (this repository)
- **Runtime Data**: Dynamic content loaded from external repositories

## Repository Structure

### `/src/mindswarm/` - Main Package
Core Python package containing all engine infrastructure.

#### `/src/mindswarm/core/` - Core Infrastructure
Fundamental protocols and infrastructure:
- `exceptions.py` - Core exception classes
- `logging.py` - Structured logging infrastructure
- `structured_logging.py` - Structured logging configuration
- `message_flow_tracer.py` - Message flow debugging utilities
- `communication/` - ✅ RFC2822 mail system (MIGRATED)
  - See `/src/mindswarm/core/communication/CODEMAP.md` for details

#### `/src/mindswarm/server/` - Server Infrastructure  
WebSocket server and API infrastructure (to be migrated from current codebase).

#### `/src/mindswarm/services/` - Service Infrastructure
Core service framework (to be migrated, implementations stay in runtime).

#### `/src/mindswarm/tools/` - Tool Infrastructure
Tool base classes and registry system (to be migrated, implementations stay in runtime).

#### `/src/mindswarm/runtime/` - Runtime Loading System
**New infrastructure for dynamic runtime data loading:**
- `loader.py` - Runtime component loader
- `registry.py` - Runtime component registry
- `discovery.py` - Component discovery system

#### `/src/mindswarm/storage/` - Storage Interfaces
Storage abstractions and interfaces (to be migrated).

#### `/src/mindswarm/schemas/` - Data Models
Pydantic models and validation schemas (to be migrated).

#### `/src/mindswarm/auth/` - Authentication Infrastructure
Authentication and authorization framework (to be migrated).

#### `/src/mindswarm/utils/` - Core Utilities
Core utilities and helper functions (to be migrated).

### `/tests/` - Test Suite
Comprehensive test coverage for engine functionality:
- `unit/` - Unit tests for individual components
- `integration/` - Integration tests for system interactions
- `e2e/` - End-to-end tests for complete workflows
- `conftest.py` - Shared pytest fixtures

### `/docs/` - Documentation
Engine architecture and API documentation.

## Key Files

### Package Configuration
- `pyproject.toml` - Project metadata, dependencies, tool configs
- `requirements.txt` - Core engine dependencies only
- `README.md` - Engine overview and usage guide

### Development Configuration
- `.gitignore` - Git ignore patterns
- `.pre-commit-config.yaml` - Code quality hooks
- `CODEMAP.md` - This repository structure guide

## Migration Status

### ✅ Completed Components
- Basic package structure
- Core exception classes
- Logging infrastructure foundation
- Structured logging configuration
- Communication system (RFC2822 mail protocol)
- Message flow tracing utilities
- Runtime loading framework placeholders
- Test infrastructure
- Development tooling setup

### 🚧 In Progress (Current Phase)
**Phase 1.3**: Extract core infrastructure components
- ✅ Communication system migrated
- ✅ Logging infrastructure migrated (including narrative logger!)
- 📋 Server infrastructure (WebSocket, auth)
- 📋 Tool base classes and registry
- 📋 Storage and schema infrastructure

### 📋 Planned Components
- Core infrastructure migration from mindswarm-core-private
- Tool system infrastructure migration
- Service framework migration
- Runtime loading implementation
- Hot reload capabilities

## Development Workflow

### Setup
```bash
# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -e ".[dev]"

# Set up pre-commit hooks  
pre-commit install
```

### Testing
```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=mindswarm --cov-report=html

# Run specific test categories
pytest tests/unit/
pytest -m "not slow"
```

### Code Quality
```bash
# Format and lint
black src/ tests/
isort src/ tests/ 
ruff check src/ tests/
mypy src/

# Run all checks
pre-commit run --all-files
```

## Architecture Principles

### 1. Engine/Runtime Separation
- **Engine**: Stable infrastructure, protocols, interfaces
- **Runtime**: Dynamic data, implementations, configurations

### 2. Interface Stability
- Engine interfaces remain stable across versions
- Runtime data can evolve independently

### 3. Dynamic Loading
- All runtime components loaded dynamically
- Hot reload without engine restart
- Validation and error handling for runtime data

### 4. Agent-First Design
- Everything driven by intelligent agents
- Mail-based communication protocol
- No direct CRUD operations

## Current Implementation Status

This repository contains the foundational structure for the MindSwarm Core engine. The actual implementation components will be migrated from the existing mindswarm-core-private repository through the planned migration phases.

**Next Steps**: 
- Complete Phase 1.3: Extract core infrastructure components
- Implement Phase 1.4: Runtime data loading framework
- Begin component migration from existing codebase

## Related Repositories

- **mindswarm-runtime**: Dynamic runtime data repository (to be created)
- **mindswarm-core-private**: Current implementation (migration source)

This represents the foundation for achieving true agent-driven system evolution while maintaining a stable, secure execution engine.