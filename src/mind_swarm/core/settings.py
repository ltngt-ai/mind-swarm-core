"""
Centralized settings management for Mind-Swarm Core.

Uses pydantic for configuration validation and environment variable handling.
"""

from pathlib import Path
from typing import Any

from pydantic import Field
from pydantic_settings import BaseSettings


class MindSwarmSettings(BaseSettings):
    """Core Mind-Swarm settings."""

    # Server Configuration
    host: str = Field(default="0.0.0.0", description="Server host")
    port: int = Field(default=8000, description="Server port")
    log_level: str = Field(default="INFO", description="Logging level")

    # Security
    jwt_secret: str = Field(
        default="test-secret-key", description="JWT secret key for authentication"
    )

    # AI Models
    openrouter_api_key: str = Field(default="", description="OpenRouter API key")
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1", description="OpenRouter base URL"
    )
    default_model: str = Field(
        default="google/gemini-2.0-flash", description="Default AI model"
    )

    # Paths
    runtime_path: str = Field(
        default="../mind-swarm-runtime", description="Path to runtime directory"
    )
    data_dir: str = Field(default="~/.mind-swarm/data", description="Data directory")
    subspaces_dir: str = Field(
        default="~/.mind-swarm/subspaces",
        description="Base directory for all subspaces",
    )

    # Domain Configuration
    mindswarm_domain: str = Field(
        default="local.mind-swarm.ai",
        description="Mind-Swarm domain for agent email addresses",
    )

    # Feature Flags
    enable_hot_reload: bool = Field(default=True, description="Enable hot reload")

    # Sandbox Configuration
    # REMOVED: sandbox_enabled - sandboxing is ALWAYS on for security
    sandbox_enforcement: str = Field(
        default="strict",
        description="Sandbox enforcement mode: logging, permissive, strict",
    )

    # MLflow Configuration
    mlflow_enabled: bool = Field(default=False, description="Enable MLflow tracking")
    mlflow_tracking_uri: str = Field(
        default="file:./mlruns", description="MLflow tracking server URI"
    )
    mlflow_experiment_prefix: str = Field(
        default="DSPy_MBrain", description="MLflow experiment name prefix"
    )
    mlflow_auto_log: bool = Field(
        default=True, description="Enable MLflow DSPy autologging"
    )

    # CORS
    cors_origins: list[str] = Field(default=["*"], description="CORS origins")

    # GitHub Integration (optional)
    github_token: str | None = Field(
        default=None, description="GitHub personal access token"
    )

    class Config:
        env_prefix = "MIND_SWARM_"
        case_sensitive = False

    @property
    def runtime_paths(self) -> list[Path]:
        """Get runtime paths as Path objects."""
        return [Path(self.runtime_path).resolve()]

    def get_config_dict(self) -> dict[str, Any]:
        """Get configuration as dictionary for backward compatibility."""
        return {
            "host": self.host,
            "port": self.port,
            "log_level": self.log_level,
            "data_dir": self.data_dir,
            "runtime_paths": self.runtime_paths,
            "cors_origins": self.cors_origins,
            "openrouter_api_key": self.openrouter_api_key,
            "default_model": self.default_model,
            "enable_hot_reload": self.enable_hot_reload,
            "mlflow": {
                "enabled": self.mlflow_enabled,
                "tracking_uri": self.mlflow_tracking_uri,
                "experiment_prefix": self.mlflow_experiment_prefix,
                "auto_log": self.mlflow_auto_log,
            },
        }


# Global settings instance
_settings: MindSwarmSettings | None = None


def get_settings() -> MindSwarmSettings:
    """Get global settings instance."""
    global _settings
    if _settings is None:
        _settings = MindSwarmSettings()
    return _settings
