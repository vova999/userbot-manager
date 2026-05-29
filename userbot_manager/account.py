"""Account: wraps one TelegramClient plus its safety gateway and metadata."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional

from telethon import TelegramClient
from telethon.sessions import StringSession

from .config import PACKAGE_DIR, AccountConfig, Defaults
from .logging_setup import account_logger
from .safety import SafetyGateway, SharedSafetyState


def _build_proxy(proxy: Optional[Dict[str, Any]]):
    """Convert YAML proxy dict to the form python-socks/Telethon expects, or None."""
    if not proxy:
        return None
    # python-socks dict form accepted by Telethon's connection layer.
    out = {"proxy_type": proxy.get("type", "socks5"),
           "addr": proxy["addr"],
           "port": int(proxy["port"])}
    if proxy.get("username"):
        out["username"] = proxy["username"]
    if proxy.get("password"):
        out["password"] = proxy["password"]
    if "rdns" in proxy:
        out["rdns"] = proxy["rdns"]
    return out


def _resolve_session(cfg: AccountConfig):
    """Return a Telethon session: StringSession if configured, else a file path."""
    if cfg.string_session:
        return StringSession(cfg.string_session)
    session_path = cfg.session or f"sessions/{cfg.name}"
    p = Path(session_path)
    if not p.is_absolute():
        p = PACKAGE_DIR / p
    p.parent.mkdir(parents=True, exist_ok=True)
    return str(p)


class Account:
    def __init__(self, cfg: AccountConfig, defaults: Defaults, index: int, shared: SharedSafetyState):
        self.name = cfg.name
        self.persona = cfg.persona
        self.index = index
        self.cfg = cfg
        self.log: logging.Logger = account_logger(cfg.name)
        self.client = TelegramClient(
            _resolve_session(cfg),
            cfg.api_id,
            cfg.api_hash,
            proxy=_build_proxy(cfg.proxy),
            flood_sleep_threshold=defaults.flood_sleep_threshold,
        )
        self.safety = SafetyGateway(self, defaults, shared)

    async def start(self) -> None:
        """Connect and ensure the session is authorized (no interactive login here)."""
        await self.client.connect()
        if not await self.client.is_user_authorized():
            await self.client.disconnect()
            raise RuntimeError(
                f"account {self.name!r} is not authorized. Run: "
                f"python -m userbot_manager.login --account {self.name}"
            )
        me = await self.client.get_me()
        self.log.info("started as %s (id=%s)", getattr(me, "username", None) or me.first_name, me.id)

    async def stop(self) -> None:
        if self.client.is_connected():
            await self.client.disconnect()
        self.log.info("disconnected")
