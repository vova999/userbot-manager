"""Orchestrator: build accounts + rules, register handlers, run, shut down."""
from __future__ import annotations

import asyncio
import logging
import signal
from typing import List, Optional

from telethon import events

from .account import Account
from .config import Config, load_config
from .dedup import SeenStore
from .logging_setup import setup_logging
from .safety import SharedSafetyState
from .triggers import Rule, build_rules

log = logging.getLogger("ubm.manager")


def _register_rules(account: Account, rules: List[Rule], seen: SeenStore, dry_run: bool) -> None:
    """Attach one NewMessage handler per enabled rule to this account's client."""
    for rule in rules:
        if not rule.enabled:
            continue

        async def _handler(event, rule=rule, account=account):
            try:
                if not await rule.trigger.matches(event):
                    return
                if seen.already(account.name, event.chat_id, event.id):
                    return
                actions = await rule.responder.respond(event, account)
                if not actions:
                    return
                await account.safety.perform(event, actions, rule.name, dry_run=dry_run)
            except Exception:  # one bad handler must not kill the client
                account.log.exception("error handling rule=%s", rule.name)

        # Listen only on the rule's chats; incoming only (ignore our own messages).
        account.client.add_event_handler(
            _handler, events.NewMessage(chats=rule.chats or None, incoming=True)
        )
        account.log.info("registered rule=%s on chats=%s", rule.name, rule.chats or "<all>")


async def run(config_path: Optional[str] = None) -> None:
    cfg: Config = load_config(config_path)
    setup_logging(cfg.app.log_level)

    if cfg.app.dry_run:
        log.warning("DRY-RUN mode: no messages will be sent.")

    rules = build_rules(cfg.rules)
    shared = SharedSafetyState()
    seen = SeenStore()
    accounts = [
        Account(ac, cfg.defaults, i, shared) for i, ac in enumerate(cfg.accounts)
    ]

    started: List[Account] = []
    try:
        for acct in accounts:
            await acct.start()
            _register_rules(acct, rules, seen, cfg.app.dry_run)
            started.append(acct)

        if not started:
            log.error("no accounts started; exiting.")
            return

        stop_event = asyncio.Event()
        _install_signal_handlers(stop_event)
        log.info("running %d account(s); press Ctrl+C to stop.", len(started))

        # Run until either a client disconnects or we get a stop signal.
        disconnects = [asyncio.ensure_future(a.client.disconnected) for a in started]
        stop_wait = asyncio.ensure_future(stop_event.wait())
        await asyncio.wait(disconnects + [stop_wait], return_when=asyncio.FIRST_COMPLETED)
    finally:
        for acct in started:
            try:
                await acct.stop()
            except Exception:
                acct.log.exception("error during shutdown")


def _install_signal_handlers(stop_event: asyncio.Event) -> None:
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:  # e.g. Windows
            pass
