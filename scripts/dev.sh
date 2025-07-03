#!/bin/bash
# Quick development environment activation

# Ensure we're in the right directory
cd "$(dirname "${BASH_SOURCE[0]}")/.."

# Activate virtual environment
source .venv/bin/activate

echo "🚀 Mind-Swarm Core development environment activated"
echo "📍 $(pwd)"
echo "🐍 $(python --version)"
echo "📦 mindswarm-core $(python -c 'import mindswarm; print(mindswarm.__version__)')"
echo ""
echo "Available commands:"
echo "  pytest                    # Run tests"
echo "  pytest --cov             # Run tests with coverage"
echo "  pre-commit run --all     # Run quality checks"
echo "  black src/ tests/        # Format code"
echo "  mypy src/                # Type checking"
echo ""

# Start a new shell with the environment
exec "$SHELL"
