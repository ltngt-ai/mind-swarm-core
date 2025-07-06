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

# Mind-Swarm domain
MINDSWARM_DOMAIN = "mind-swarm.ai"
MINDSWARM_LOCAL_DOMAIN = f"local.{MINDSWARM_DOMAIN}"

# System agent emails
ROOT_AGENT_EMAIL = f"root@system.{MINDSWARM_LOCAL_DOMAIN}"
CONTEXT_MANAGER_EMAIL = f"context_manager@system.{MINDSWARM_LOCAL_DOMAIN}"
