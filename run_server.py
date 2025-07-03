#!/usr/bin/env python3
"""
Runner script for Mind-Swarm server to avoid sys.modules warning.
"""
import os
import sys

# Load environment variables from .env file
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass  # dotenv not available, continue without it

# Add src to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

# noqa: E402 - Path modification is required before imports
# IMPORTANT: Setup logging BEFORE importing any mindswarm modules
# This ensures all module-level loggers are properly configured
from mind_swarm.core import setup_logging  # noqa: E402
from mind_swarm.server.main import main  # noqa: E402

# Get log level from environment or default
log_level = os.environ.get("LOG_LEVEL", "INFO")
setup_logging(level=log_level)

if __name__ == "__main__":
    main()
