#!/usr/bin/env python3
"""
Runner script for MindSwarm server to avoid sys.modules warning.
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

# IMPORTANT: Setup logging BEFORE importing any mindswarm modules
# This ensures all module-level loggers are properly configured
from mindswarm.core import setup_logging

# Get log level from environment or default
log_level = os.environ.get("LOG_LEVEL", "INFO")
setup_logging(level=log_level)

# NOW import and run main
from mindswarm.server.main import main

if __name__ == "__main__":
    main()
