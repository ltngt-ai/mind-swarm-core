"""
Utilities for API key loading and configuration.

Shared utilities for loading API keys from various sources,
used by both traditional AI loops and M-brain executors.
"""

import os
from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


def load_api_key(
    config_dict: dict[str, Any] | None = None,
    default_config: dict[str, Any] | None = None,
    env_var: str = "OPENROUTER_API_KEY",
) -> str:
    """
    Load API key from various sources in priority order.
    
    Args:
        config_dict: Primary configuration dictionary
        default_config: Default/fallback configuration 
        env_var: Environment variable name to check
        
    Returns:
        API key string (may be empty if not found)
    """
    # 1. Try direct api_key field in config_dict
    if config_dict and config_dict.get("api_key"):
        logger.debug("Using API key from config_dict")
        return config_dict["api_key"]
    
    # 2. Try environment variable (without MIND_SWARM_ prefix for compatibility)
    api_key = os.environ.get(env_var)
    if api_key:
        logger.info(f"Using API key from {env_var} environment variable")
        return api_key
    
    # 3. Try openrouter section in default config
    if default_config:
        api_key = default_config.get("openrouter", {}).get("api_key")
        if api_key:
            logger.info("Using API key from default config")
            return api_key
    
    # 4. Try top-level api_key in default config
    if default_config and default_config.get("api_key"):
        logger.info("Using API key from default config (top-level)")
        return default_config["api_key"]
    
    logger.warning(
        f"No API key found in config_dict, environment ({env_var}), or default config"
    )
    return ""