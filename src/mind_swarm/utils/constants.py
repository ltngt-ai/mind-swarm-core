"""
Mind-Swarm global constants.

Provides easy access to common paths and values throughout the codebase.
"""

from pathlib import Path

# Mind-Swarm root directory (mind-swarm-core)
# This file is at src/mind_swarm/utils/constants.py
# So we need to go up 4 levels: constants.py -> utils -> mind_swarm -> src -> root
MIND_SWARM_ROOT = Path(__file__).parent.parent.parent.parent.resolve()

# Common subdirectories
CONFIG_DIR = MIND_SWARM_ROOT / "config"
TESTS_DIR = MIND_SWARM_ROOT / "tests"

# Application name and branding
APP_NAME = "mind-swarm"
APP_DISPLAY_NAME = "Mind-Swarm"

# Directory names - IMPORTANT: Use these constants to avoid inconsistency
DEFAULT_DATA_DIR_NAME = f".{APP_NAME}"  # ~/.mind-swarm
DEFAULT_DATA_SUBDIR = "data"  # ~/.mind-swarm/data
DEFAULT_DATA_PATH = f"~/{DEFAULT_DATA_DIR_NAME}/{DEFAULT_DATA_SUBDIR}"

# Project structure
PROJECT_MARKER_DIR = f".{APP_NAME}"  # .mind-swarm directory in each project
PROJECT_CONFIG_FILE = "project.json"  # .mind-swarm/project.json


# Mind-Swarm domain - dynamically loaded from settings
# Import is done inside functions to avoid circular imports
def get_mindswarm_domain() -> str:
    """Get the configured Mind-Swarm domain."""
    from mind_swarm.core.settings import get_settings

    return get_settings().mindswarm_domain


# System agent emails - use dynamic domain
def get_root_agent_email() -> str:
    """Get the root agent email address."""
    return f"root@system.{get_mindswarm_domain()}"


def get_context_manager_email() -> str:
    """Get the context manager email address."""
    return f"context_manager@system.{get_mindswarm_domain()}"
