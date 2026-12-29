"""Render the statistics as SVG files."""

from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined

from . import layout
from .stats import Stats

CARDS = {"overview.svg": layout.overview, "languages.svg": layout.languages}

_templates = Environment(
    loader=PackageLoader("github_stats"),
    autoescape=True,
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
)


def render(card: str, stats: Stats) -> str:
    return _templates.get_template(card).render(card=CARDS[card](stats))


def write_cards(stats: Stats, folder: Path) -> None:
    # Render everything first, so a failure leaves the old images in place
    images = {card: render(card, stats) for card in CARDS}
    folder.mkdir(parents=True, exist_ok=True)
    for card, svg in images.items():
        (folder / card).write_text(svg, encoding="utf-8")
