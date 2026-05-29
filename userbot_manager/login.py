"""First-run interactive auth for one account.

    python -m userbot_manager.login --account alice
    python -m userbot_manager.login --account alice --print-string

Creates the SQLite session file (so the manager can run non-interactively),
and optionally prints a portable StringSession to paste into .env.
"""
from __future__ import annotations

import argparse
import asyncio

from telethon import TelegramClient
from telethon.sessions import StringSession

from .account import _build_proxy, _resolve_session
from .config import load_config


async def _login(account_name: str, print_string: bool, config_path: str = None) -> None:
    cfg = load_config(config_path)
    acct = next((a for a in cfg.accounts if a.name == account_name), None)
    if acct is None:
        raise SystemExit(f"No account named {account_name!r} in config. "
                         f"Known: {[a.name for a in cfg.accounts]}")

    client = TelegramClient(
        _resolve_session(acct),
        acct.api_id,
        acct.api_hash,
        proxy=_build_proxy(acct.proxy),
        flood_sleep_threshold=cfg.defaults.flood_sleep_threshold,
    )
    # client.start() prompts for the login code (and 2FA password) on stdin.
    await client.start(phone=acct.phone)
    me = await client.get_me()
    print(f"Logged in as {getattr(me, 'username', None) or me.first_name} (id={me.id}).")
    print(f"Session saved for account {account_name!r}.")

    if print_string:
        string = StringSession.save(client.session)
        print("\nStringSession (store in .env, keep it SECRET):\n")
        print(string)

    await client.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(description="Interactive login for one account.")
    parser.add_argument("--account", required=True, help="account name from config.yaml")
    parser.add_argument("--print-string", action="store_true",
                        help="also print a portable StringSession")
    parser.add_argument("-c", "--config", default=None, help="path to config.yaml")
    args = parser.parse_args()
    asyncio.run(_login(args.account, args.print_string, args.config))


if __name__ == "__main__":
    main()
