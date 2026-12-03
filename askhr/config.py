"""Runtime configuration.

Endpoints, keys and the chat model come ONLY from the eleven environment
variables of the integration contract (client/integration-contract.md).
Everything else (timeouts, lexicons, excluded documents) lives in
config/askhr.yaml so it can be changed without code.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONTRACT_VARS = (
    "HRIS_BASE_URL", "HRIS_API_KEY",
    "LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL", "LLM_API_KEY",
    "LLM_CIN_BASE_URL", "LLM_CIN_API_KEY",
    "EMBEDDING_MODEL", "EMBEDDING_BASE_URL", "EMBEDDING_API_KEY",
)


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


@dataclass(frozen=True)
class Settings:
    hris_base_url: str
    hris_api_key: str
    llm_provider: str
    llm_model: str
    llm_base_url: str
    llm_api_key: str
    llm_cin_base_url: str
    llm_cin_api_key: str
    embedding_model: str
    embedding_base_url: str
    embedding_api_key: str
    policies_dir: Path
    yaml: dict[str, Any] = field(default_factory=dict)

    @property
    def cin_configured(self) -> bool:
        return bool(self.llm_cin_base_url and self.llm_cin_api_key)

    def cfg(self, *path: str, default: Any = None) -> Any:
        node: Any = self.yaml
        for key in path:
            if not isinstance(node, dict) or key not in node:
                return default
            node = node[key]
        return node


def load_yaml(path: Path | None = None) -> dict[str, Any]:
    path = path or Path(os.environ.get("ASKHR_CONFIG", ROOT / "config" / "askhr.yaml"))
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_settings() -> Settings:
    return Settings(
        hris_base_url=_env("HRIS_BASE_URL").rstrip("/"),
        hris_api_key=_env("HRIS_API_KEY"),
        llm_provider=(_env("LLM_PROVIDER") or "anthropic").lower(),
        llm_model=_env("LLM_MODEL"),
        llm_base_url=_env("LLM_BASE_URL").rstrip("/"),
        llm_api_key=_env("LLM_API_KEY"),
        llm_cin_base_url=_env("LLM_CIN_BASE_URL").rstrip("/"),
        llm_cin_api_key=_env("LLM_CIN_API_KEY"),
        embedding_model=_env("EMBEDDING_MODEL"),
        embedding_base_url=_env("EMBEDDING_BASE_URL").rstrip("/"),
        embedding_api_key=_env("EMBEDDING_API_KEY"),
        policies_dir=Path(os.environ.get("ASKHR_POLICIES_DIR", ROOT / "client" / "policies")),
        yaml=load_yaml(),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
