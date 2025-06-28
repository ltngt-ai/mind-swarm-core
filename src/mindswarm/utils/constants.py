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
TEMPLATES_DIR = MINDSWARM_ROOT / "templates"
PROMPTS_DIR = MINDSWARM_ROOT / "prompts"
TESTS_DIR = MINDSWARM_ROOT / "tests"

# Config subdirectories
AGENTS_CONFIG_DIR = CONFIG_DIR / "agents"
TOOLS_CONFIG_DIR = CONFIG_DIR / "tools"
SHARED_AGENTS_CONFIG_DIR = AGENTS_CONFIG_DIR / "shared"

# Template subdirectories
STATIC_TEMPLATES_DIR = TEMPLATES_DIR / "static"
DYNAMIC_TEMPLATES_DIR = TEMPLATES_DIR / "dynamic"
