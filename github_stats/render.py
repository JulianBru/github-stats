"""Render the statistics as SVG files."""

from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined

from .stats import Stats

CARDS = ("overview.svg", "languages.svg")

_templates = Environment(
    loader=PackageLoader("github_stats"),
    autoescape=True,
    undefined=StrictUndefined,
    keep_trailing_newline=True,
)


def render(card: str, stats: Stats) -> str:
    return _templates.get_template(card).render(stats=stats)


def write_cards(stats: Stats, folder: Path) -> None:
    # Render everything first, so a failure leaves the old images in place
    images = {card: render(card, stats) for card in CARDS}
    folder.mkdir(parents=True, exist_ok=True)
    for card, svg in images.items():
        (folder / card).write_text(svg, encoding="utf-8")
