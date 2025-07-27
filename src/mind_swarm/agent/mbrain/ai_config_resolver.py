"""AI Configuration Resolver

This module resolves AI configurations, supporting both direct configurations
and preset references from the runtime ai_presets.yaml file.
"""

from pathlib import Path
from typing import Any

import yaml

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class AIConfigResolver:
    """Resolves AI configurations with preset support."""

    def __init__(self, runtime_paths: list[Path]):
        """Initialize with runtime paths to search for presets.

        Args:
            runtime_paths: List of runtime paths to search for ai_presets.yaml
        """
        self.runtime_paths = runtime_paths
        self._presets_cache: dict[str, dict[str, Any]] | None = None

    def load_presets(self) -> dict[str, dict[str, Any]]:
        """Load AI presets from runtime paths.

        Returns:
            Dictionary mapping preset names to their configurations
        """
        if self._presets_cache is not None:
            return self._presets_cache

        presets = {}

        # Search for ai_presets.yaml in runtime paths
        for runtime_path in self.runtime_paths:
            presets_file = runtime_path / "ai_presets.yaml"

            if presets_file.exists():
                try:
                    with open(presets_file) as f:
                        config = yaml.safe_load(f)

                    # Convert list to dict for easier lookup
                    for preset in config.get("ai_presets", []):
                        name = preset.pop("name")
                        presets[name] = preset

                    logger.info(
                        f"Loaded {len(presets)} AI presets from {presets_file}: {list(presets.keys())}"
                    )
                    break  # Use first found presets file

                except Exception as e:
                    logger.error(f"Failed to load AI presets from {presets_file}: {e}")

        if not presets:
            logger.warning("No AI presets found in runtime paths")

        self._presets_cache = presets
        return presets

    def resolve_ai_config(
        self,
        ai_config: dict[str, Any] | None,
        default_config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Resolve an AI configuration, expanding preset references.

        Args:
            ai_config: Configuration that may contain a 'preset' field
            default_config: Default configuration to use as base

        Returns:
            Resolved configuration with preset values merged
        """
        # Start with default config if provided
        result = (default_config or {}).copy()

        # If no ai_config provided, return default
        if not ai_config:
            return result

        # Check if this config uses a preset
        preset_name = ai_config.get("preset")
        if preset_name:
            presets = self.load_presets()
            preset = presets.get(preset_name)

            if preset:
                # Merge preset into result (preset overrides default)
                result.update(preset)
                logger.info(f"Applied preset '{preset_name}': {preset}")
            else:
                logger.warning(f"Preset '{preset_name}' not found, using direct config")

        # Update with any explicit values from ai_config (overrides everything)
        for key, value in ai_config.items():
            if key != "preset" and value is not None:
                result[key] = value

        # Ensure required fields
        if "provider" not in result:
            result["provider"] = "openrouter"
        if "model" not in result and "model_name" not in result:
            # Try to get default preset
            presets = self.load_presets()
            default_preset = presets.get("default", {})
            if default_preset:
                result.update(default_preset)
            else:
                # Ultimate fallback
                result["model"] = "google/gemini-2.0-flash-exp"

        return result

    def resolve_brain_ai_config(
        self,
        brain_config: dict[str, Any],
        default_ai_config: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Resolve AI configuration for a specific brain.

        Args:
            brain_config: Brain configuration that may have ai_config
            default_ai_config: Default AI config from agent

        Returns:
            Resolved AI configuration or None if brain uses default
        """
        brain_ai_config = brain_config.get("ai_config")

        # If brain has no ai_config, it uses the agent default
        if not brain_ai_config:
            return None

        # Resolve the brain's AI config
        return self.resolve_ai_config(brain_ai_config, default_ai_config)
