"""Entry point: ``python -m userbot_manager`` runs all configured bots."""
from __future__ import annotations

import argparse
import asyncio

from .manager import run


def main() -> None:
    parser = argparse.ArgumentParser(description="Run all configured userbots.")
    parser.add_argument("-c", "--config", default=None, help="path to config.yaml")
    args = parser.parse_args()
    try:
        asyncio.run(run(args.config))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
