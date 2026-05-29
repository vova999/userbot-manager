"""Configuration loading: YAML for structure, .env for secrets.

The YAML file never holds api_id/api_hash/string sessions directly; it
references environment variable *names* (e.g. ``api_id_env: ALICE_API_ID``).
Secrets live in ``userbot_manager/.env`` (gitignored) and are loaded via
python-dotenv.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - dotenv is optional but recommended
    def load_dotenv(*_args, **_kwargs):  # type: ignore
        return False


PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = PACKAGE_DIR / "config.yaml"
DEFAULT_ENV_PATH = PACKAGE_DIR / ".env"


class ConfigError(Exception):
    """Raised when configuration is missing or invalid."""


@dataclass
class Defaults:
    flood_sleep_threshold: int = 60
    min_reply_delay: float = 8.0
    max_reply_delay: float = 40.0
    stagger_seconds: float = 15.0
    max_sends_per_hour: int = 20
    chat_cooldown: float = 300.0
    use_typing_action: bool = True


@dataclass
class AppConfig:
    log_level: str = "INFO"
    dry_run: bool = False
    control_chat: Optional[Any] = None


@dataclass
class AccountConfig:
    name: str
    api_id: int
    api_hash: str
    session: Optional[str] = None          # SQLite path (relative to package dir)
    string_session: Optional[str] = None   # resolved value, if string_session_env was set
    phone: Optional[str] = None
    proxy: Optional[Dict[str, Any]] = None
    persona: str = "default"


@dataclass
class RuleConfig:
    name: str
    trigger: Dict[str, Any]
    responder: Dict[str, Any]
    chats: List[Any]
    enabled: bool = True


@dataclass
class Config:
    app: AppConfig
    defaults: Defaults
    accounts: List[AccountConfig]
    rules: List[RuleConfig]


def _require_env(var_name: str, owner: str) -> str:
    value = os.environ.get(var_name)
    if value is None or value == "":
        raise ConfigError(
            f"{owner}: environment variable {var_name!r} is not set. "
            f"Add it to {DEFAULT_ENV_PATH} (see .env.example)."
        )
    return value


def _build_account(raw: Dict[str, Any]) -> AccountConfig:
    name = raw.get("name")
    if not name:
        raise ConfigError("Each account needs a 'name'.")

    api_id_env = raw.get("api_id_env")
    api_hash_env = raw.get("api_hash_env")
    if not api_id_env or not api_hash_env:
        raise ConfigError(f"account {name!r}: 'api_id_env' and 'api_hash_env' are required.")

    api_id_raw = _require_env(api_id_env, f"account {name!r}")
    try:
        api_id = int(api_id_raw)
    except ValueError as exc:
        raise ConfigError(f"account {name!r}: {api_id_env}={api_id_raw!r} is not an integer.") from exc

    string_session = None
    string_session_env = raw.get("string_session_env")
    if string_session_env:
        string_session = _require_env(string_session_env, f"account {name!r}")

    return AccountConfig(
        name=name,
        api_id=api_id,
        api_hash=_require_env(api_hash_env, f"account {name!r}"),
        session=raw.get("session"),
        string_session=string_session,
        phone=raw.get("phone"),
        proxy=raw.get("proxy"),
        persona=raw.get("persona", "default"),
    )


def load_config(path: Optional[os.PathLike] = None, env_path: Optional[os.PathLike] = None) -> Config:
    """Load and validate configuration from YAML, resolving secrets from .env."""
    cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
    if not cfg_path.exists():
        raise ConfigError(
            f"Config file not found at {cfg_path}. "
            f"Copy config.example.yaml to config.yaml and edit it."
        )

    load_dotenv(env_path or DEFAULT_ENV_PATH)

    with open(cfg_path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    app = AppConfig(**(raw.get("app") or {}))
    defaults = Defaults(**(raw.get("defaults") or {}))

    accounts_raw = raw.get("accounts") or []
    if not accounts_raw:
        raise ConfigError("No accounts configured. Add at least one entry under 'accounts'.")
    accounts = [_build_account(a) for a in accounts_raw]

    names = [a.name for a in accounts]
    if len(names) != len(set(names)):
        raise ConfigError("Account names must be unique.")

    rules = [
        RuleConfig(
            name=r["name"],
            trigger=r.get("trigger") or {},
            responder=r.get("responder") or {},
            chats=r.get("chats") or [],
            enabled=r.get("enabled", True),
        )
        for r in (raw.get("rules") or [])
    ]
    if not rules:
        raise ConfigError("No rules configured. Add at least one entry under 'rules'.")

    return Config(app=app, defaults=defaults, accounts=accounts, rules=rules)
