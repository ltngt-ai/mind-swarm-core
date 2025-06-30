"""
MindSwarm global constants.

Provides easy access to common paths and values throughout the codebase.
"""

from pathlib import Path

# MindSwarm root directory (mindswarm-core)
# This file is at src/mindswarm/utils/constants.py
# So we need to go up 4 levels: constants.py -> utils -> mindswarm -> src -> root
MINDSWARM_ROOT = Path(__file__).parent.parent.parent.parent.resolve()

# Common subdirectories
CONFIG_DIR = MINDSWARM_ROOT / "config"
TESTS_DIR = MINDSWARM_ROOT / "tests"
