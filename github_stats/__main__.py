"""Command line entry point: python -m github_stats"""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

from .client import GitHubClient, GitHubError
from .config import Config, ConfigError
from .render import write_cards
from .state import fill_from_last_run
from .stats import collect


async def run(config: Config, output: Path) -> None:
    async with GitHubClient(config.token) as client:
        stats = await collect(client, config)
    write_cards(fill_from_last_run(stats, output / "state.json"), output)


def main() -> int:
    parser = argparse.ArgumentParser(prog="github-stats", description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("generated"), help="target folder")
    args = parser.parse_args()
    # httpx logs every URL at INFO level, which would leak private repository names
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    try:
        asyncio.run(run(Config.from_env(os.environ), args.output))
    except (ConfigError, GitHubError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
