#!/bin/bash
# Mind-Swarm Core Development Environment Setup

set -e

echo "🚀 Setting up Mind-Swarm Core development environment..."

# Check Python version
python_version=$(python3 --version | cut -d' ' -f2)
echo "📍 Using Python $python_version"

# Create virtual environment if it doesn't exist
if [ ! -d ".venv" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv .venv
else
    echo "✅ Virtual environment already exists"
fi

# Activate virtual environment
echo "🔧 Activating virtual environment..."
source .venv/bin/activate

# Upgrade pip
echo "⬆️ Upgrading pip..."
pip install --upgrade pip

# Install package in development mode with all dependencies
echo "📚 Installing mindswarm-core with development dependencies..."
pip install -e ".[dev,docs,testing]"

# Install pre-commit hooks
echo "🔗 Installing pre-commit hooks..."
pre-commit install

# Verify installation
echo "✅ Verifying installation..."
python -c "import mindswarm; print(f'Mind-Swarm Core {mindswarm.__version__} installed successfully')"

echo ""
echo "🎉 Development environment setup complete!"
echo ""
echo "To activate the environment:"
echo "  source .venv/bin/activate"
echo ""
echo "To run tests:"
echo "  pytest"
echo ""
echo "To run code quality checks:"
echo "  pre-commit run --all-files"
echo ""
echo "To deactivate:"
echo "  deactivate"
