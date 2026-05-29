"""Dry-run the trigger->responder pipeline against a fake post — no network.

    python -m userbot_manager.simulate --text "Tonight: Arsenal vs Chelsea, kick off 20:00"
    python -m userbot_manager.simulate --rule football_predictions --text "..."

Reads config.yaml for accounts (name/persona only) and rules, then for each
matching rule prints what EACH account would reply. Does not require .env
secrets and never connects to Telegram — this is the primary local check that
(a) the trigger fires and (b) accounts produce DISTINCT output.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path
from typing import List, Optional

import yaml

from .config import DEFAULT_CONFIG_PATH, RuleConfig
from .triggers import build_rules


class _FakeEvent:
    def __init__(self, text: str, chat_id, msg_id):
        self.raw_text = text
        self.text = text
        self.chat_id = chat_id
        self.id = msg_id


class _FakeAccount:
    def __init__(self, name: str, persona: str, index: int):
        self.name = name
        self.persona = persona
        self.index = index
        self.log = logging.getLogger(f"ubm.{name}")


def _load_raw(config_path: Optional[str]):
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    if not path.exists():
        raise SystemExit(f"Config not found: {path}. Copy config.example.yaml to config.yaml.")
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


async def _simulate(text: str, only_rule: Optional[str], config_path: Optional[str]) -> None:
    raw = _load_raw(config_path)

    accounts = [
        _FakeAccount(a["name"], a.get("persona", "default"), i)
        for i, a in enumerate(raw.get("accounts") or [])
    ]
    if not accounts:
        raise SystemExit("No accounts in config.")

    rule_configs = [
        RuleConfig(
            name=r["name"],
            trigger=r.get("trigger") or {},
            responder=r.get("responder") or {},
            chats=r.get("chats") or [],
            enabled=r.get("enabled", True),
        )
        for r in (raw.get("rules") or [])
    ]
    rules = build_rules(rule_configs)

    event = _FakeEvent(text, chat_id="<sim-chat>", msg_id=1)
    print(f"\nIncoming post: {text!r}\n" + "=" * 60)

    any_matched = False
    for rule in rules:
        if only_rule and rule.name != only_rule:
            continue
        matched = await rule.trigger.matches(event)
        status = "MATCH" if matched else "no match"
        print(f"\nrule={rule.name}: {status}")
        if not matched:
            continue
        any_matched = True
        seen_texts = {}
        for acct in accounts:
            actions = await rule.responder.respond(event, acct)
            for a in actions:
                dup = " (DUPLICATE!)" if a.text in seen_texts.values() else ""
                seen_texts[acct.name] = a.text
                print(f"  - {acct.name:<10} [{acct.persona:<10}] {a.kind}: {a.text}{dup}")

    if not any_matched:
        print("\n(no rules matched this text)")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Dry-run the trigger pipeline.")
    parser.add_argument("--text", required=True, help="the simulated incoming message text")
    parser.add_argument("--rule", default=None, help="only test this rule name")
    parser.add_argument("-c", "--config", default=None, help="path to config.yaml")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    asyncio.run(_simulate(args.text, args.rule, args.config))


if __name__ == "__main__":
    main()
