"""XDG config, TOML and environment settings."""
from __future__ import annotations

# - os: reads config/secret overrides from environment variables.
# - tomllib: parses the TOML config file.
# - pathlib.Path: config and data paths.
# - typing.Literal: constrains Source.kind to a fixed set.
import os
import tomllib
from pathlib import Path
from typing import Literal

# - pydantic: data models with field validation (BaseModel, Field, SecretStr).
from pydantic import BaseModel, Field, SecretStr
# - pydantic_settings: merges env vars + file into a validated Settings model.
from pydantic_settings import BaseSettings, SettingsConfigDict


# One documentation source as defined in the TOML config (or a single inline
# source on the CLI). Validated by pydantic.
class Source(BaseModel):
    """A single configured documentation source.

    Fields are pydantic-validated: ``kind`` ∈ {auto, local, web, sphinx} (default
    auto), ``max_depth`` 0-20, ``max_pages`` 1-10000, ``crawl_delay`` 0-60s. Built
    from a [[sources]] table in the TOML config or an inline CLI --source/--location
    pair, and consumed by ingest.index_source.
    """
    name: str = Field(min_length=1, max_length=128)
    location: str
    kind: Literal["auto", "local", "web", "sphinx"] = "auto"
    version: str = Field(default="", max_length=128)
    allowed_paths: list[str] = Field(default_factory=list)
    max_depth: int = Field(default=2, ge=0, le=20)
    max_pages: int = Field(default=100, ge=1, le=10000)
    crawl_delay: float = Field(default=0.1, ge=0, le=60)


# Resolves the config file path: $MDOCS_CONFIG, else XDG_CONFIG_HOME/mdocs/config.toml,
# else ~/.config/mdocs/config.toml.
def config_path() -> Path:
    """Return the config file path, resolved from env vars or XDG defaults.

    Prefers MDOCS_CONFIG, then XDG_CONFIG_HOME/mdocs/config.toml, then
    ~/.config/mdocs/config.toml. The path is user-expanded. Returns a Path.
    """
    return Path(os.environ.get("MDOCS_CONFIG", Path(os.environ.get("XDG_CONFIG_HOME",
        Path.home() / ".config")) / "mdocs" / "config.toml")).expanduser()


# Default DB path: $XDG_DATA_HOME/mdocs/mdocs.sqlite3 or ~/.local/share/mdocs/mdocs.sqlite3.
def default_db() -> Path:
    """Return the default SQLite DB path from XDG/env defaults.

    Uses XDG_DATA_HOME/mdocs/mdocs.sqlite3, or ~/.local/share/mdocs/mdocs.sqlite3
    when XDG_DATA_HOME is unset. Returns a Path (no file is created here).
    """
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "mdocs" / "mdocs.sqlite3"


# Global runtime settings: env-var overrides (MDOCS_*), TOML values, and CLI
# overrides merged by load_settings(). Secrets use SecretStr so they never print.
class Settings(BaseSettings):
    """Application-wide settings, merged from env, TOML, and CLI overrides.

    Extends pydantic BaseSettings with env prefix MDOCS_ and extra="forbid"
    (unknown keys are rejected). ``api_key`` is a SecretStr and masked on dump.
    Consumed by every CLI command and the MCP server via the settings() helper
    in cli.py.
    """
    model_config = SettingsConfigDict(env_prefix="MDOCS_", extra="forbid")
    db_path: Path = Field(default_factory=default_db)
    chunk_chars: int = Field(default=3600, ge=256, le=24000)
    max_download_bytes: int = Field(default=32 * 1024 * 1024, ge=1024, le=256 * 1024 * 1024)
    max_archive_bytes: int = Field(default=128 * 1024 * 1024, ge=1024)
    max_archive_members: int = Field(default=2000, ge=1, le=100000)
    timeout: float = Field(default=30.0, gt=0, le=300)
    tika_url: str = "http://tika.changeme.invalid:9998/tika"
    embedding_url: str = "https://embedd.llm.invalid/v1/embeddings"
    embedding_model: str = "embed_model_name"
    rerank_url: str = "https://rerank.llm.invalid/rerank"
    rerank_model: str = "rerank_model_name"
    api_key: SecretStr = SecretStr("")
    ca_bundle: Path | None = None
    semantic: bool = False
    rerank: bool = False
    candidate_k: int = Field(default=40, ge=5, le=200)
    embedding_batch: int = Field(default=16, ge=1, le=128)
    max_output_tokens: int = Field(default=6000, ge=512, le=30000)
    sources: list[Source] = Field(default_factory=list)
    # Tool-supplied endpoint overrides are only accepted when explicitly approved.
    allowed_embedding_urls: list[str] = Field(default_factory=list)
    allowed_rerank_urls: list[str] = Field(default_factory=list)
    http_host: str = "127.0.0.1"
    http_port: int = Field(default=8080, ge=1, le=65535)
    http_allowed_hosts: list[str] = Field(default_factory=list)
    http_allowed_origins: list[str] = Field(default_factory=list)


# Loads settings from a TOML file (default path), layers env-var overrides on top,
# then layers CLI overrides last. Priority: CLI > env > file.
def load_settings(path: Path | None = None, overrides: dict | None = None) -> Settings:
    """Load Settings from a TOML file with env and CLI overrides layered on top.

    ``overrides`` (from cli.py's settings()) win over env, which win over file: only
    file keys not present in the environment are kept so env vars are not clobbered.
    Returns a validated Settings instance.
    """
    path = path or config_path()
    data = {}
    if path.exists():
        with path.open("rb") as f:
            data = tomllib.load(f)
    # BaseSettings defaults to init > env; feed only file values not overridden by env.
    data = {k: v for k, v in data.items() if f"MDOCS_{k.upper()}" not in os.environ}
    data.update({k: v for k, v in (overrides or {}).items() if v is not None})
    return Settings(**data)


# Placeholder values to showcase a minimalistic TOML config.
EXAMPLE_CONFIG = """# Environment overrides: MDOCS_DB_PATH, MDOCS_TIKA_URL, ...
# Keep MDOCS_API_KEY in an environment/secret, not in this file.
# db_path = "/data/mdocs.sqlite3"
tika_url = "http://tika.changeme.invalid:9998/tika"
embedding_url = "https://embedd.llm.invalid/v1/embeddings"
embedding_model = "embed_model_name"
rerank_url = "https://rerank.llm.invalid/rerank"
rerank_model = "rerank_model_name"
semantic = false
rerank = false

# [[sources]]
# name = "python"
# location = "https://docs.python.org/3.13/"
# kind = "sphinx"
# version = "3.13"
# allowed_paths = ["/3.13/"]
# max_pages = 100
# max_depth = 2
"""
3