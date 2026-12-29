"""Turn statistics into the positions, colors and labels the templates draw.

The cards are plain SVG shapes and text, because that renders everywhere an
image does. SVG has no flow layout, so text widths are estimated here.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from .stats import Language, Stats

LEFT = 20
WIDTH = 360

BAR_COUNT, BAR_WIDTH, BAR_GAP, BAR_HEIGHT = 6, 20, 6, 68

DARK_SURFACE = "#0d1117"
LEGEND_SIZE = 6
#: From this share on, the remaining languages are too thin to see in one bar.
DOMINANT_PERCENT = 90


# Text


def compact(number: int) -> str:
    """1234 -> 1,234 and 8781902 -> 8.8M"""
    if number < 10_000:
        return f"{number:,}"
    # 999,950 and up would round to 1000.0K
    if number < 999_950:
        text, unit = f"{number / 1e3:.1f}", "K"
    elif number < 999_950_000:
        text, unit = f"{number / 1e6:.1f}", "M"
    else:
        text, unit = f"{number / 1e9:.1f}", "B"
    return text.removesuffix(".0") + unit


def percent(value: float) -> str:
    return "<0.01%" if 0 < value < 0.005 else f"{value:.2f}%"


def shorten(text: str, length: int) -> str:
    return text if len(text) <= length else text[: length - 1].rstrip() + "…"


def text_width(text: str, size: float) -> float:
    """Estimate the width in a system sans serif font."""

    def em(char: str) -> float:
        if char in "iIjl.,:;'|! ":
            return 0.29
        if char in "ftr()-/":
            return 0.38
        if char in "mwMW%@":
            return 0.88
        return 0.68 if char.isupper() else 0.61

    return size * sum(map(em, text))


def spread(widths: Sequence[float]) -> list[float]:
    """Left edges that distribute columns evenly over the card."""
    gap = (WIDTH - sum(widths)) / max(len(widths) - 1, 1)
    return [round(LEFT + sum(widths[:i]) + gap * i, 1) for i in range(len(widths))]


# Colors


def _luminance(color: str) -> float:
    channels = (int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def for_dark(color: str) -> str:
    """Lighten colors such as Lua's navy until they stand out on the dark card."""
    target = 3 * (_luminance(DARK_SURFACE) + 0.05) - 0.05
    result = color
    for step in range(1, 21):
        if _luminance(result) >= target:
            break
        mix = step / 20
        result = "#" + "".join(
            f"{round(int(color[i : i + 2], 16) * (1 - mix) + 255 * mix):02x}" for i in (1, 3, 5)
        )
    return result


# Overview card


@dataclass(frozen=True)
class YearBar:
    x: float
    y: float
    height: float
    label: str
    latest: bool

    @property
    def radius(self) -> int:
        return min(3, int(self.height) - 1)


@dataclass(frozen=True)
class Metric:
    x: float
    value: str
    label: str


@dataclass(frozen=True)
class Overview:
    title: str
    contributions: str
    bars: list[YearBar]
    metrics: list[Metric]


def overview(stats: Stats) -> Overview:
    metrics = [
        (compact(stats.lines_changed), "Lines changed"),
        (compact(stats.repositories), "Repositories"),
        (compact(stats.stars), "Stars"),
        (compact(stats.forks), "Forks"),
        (compact(stats.views), "Views, 14 days"),
    ]
    edges = spread([max(text_width(v, 16), text_width(label, 11)) for v, label in metrics])
    return Overview(
        title=f"{shorten(stats.name, 36)} on GitHub",
        contributions=f"{stats.contributions:,}",
        bars=_year_bars(stats.contributions_by_year),
        metrics=[Metric(x, v, label) for x, (v, label) in zip(edges, metrics, strict=True)],
    )


def _year_bars(by_year: dict[int, int]) -> list[YearBar]:
    if not by_year:
        return []
    last = max(by_year)
    # GitHub leaves out years without contributions
    years = list(range(min(by_year), last + 1))[-BAR_COUNT:]
    top = max(by_year.get(year, 0) for year in years) or 1
    start = LEFT + WIDTH - len(years) * (BAR_WIDTH + BAR_GAP) + BAR_GAP
    bars = []
    for i, year in enumerate(years):
        count = by_year.get(year, 0)
        height = max(3, round(BAR_HEIGHT * count / top)) if count else 1
        bars.append(
            YearBar(
                x=start + i * (BAR_WIDTH + BAR_GAP),
                y=BAR_HEIGHT - height,
                height=height,
                label=f"{year % 100:02d}",
                latest=year == last,
            )
        )
    return bars


# Languages card


@dataclass(frozen=True)
class Segment:
    x: float
    width: float
    light: str | None = None
    dark: str | None = None


@dataclass(frozen=True)
class LegendItem:
    x: float
    y: float
    name: str
    percent: str
    light: str
    dark: str


@dataclass(frozen=True)
class Languages:
    top: LegendItem | None
    bar: list[Segment]
    #: Set if the top language leaves no room for the others in one bar.
    zoom: list[Segment]
    caption: str
    more: str
    more_y: float
    legend: list[LegendItem]


def languages(stats: Stats) -> Languages:
    if not stats.languages:
        return Languages(None, [], [], "", "", 0, [])
    top, *others = stats.languages
    shown, hidden = others[:LEGEND_SIZE], others[LEGEND_SIZE:]
    dominant = bool(others) and top.percent >= DOMINANT_PERCENT
    rest = sum(language.percent for language in others)

    more = f"{len(hidden)} more" if hidden else ""
    if hidden and hidden[0].percent < 0.01:
        more += " below 0.01%"

    return Languages(
        top=LegendItem(LEFT, 69, shorten(top.name, 24), percent(top.percent), *_colors(top)),
        bar=_segments([top], rest) if dominant else _segments([top, *shown], _total(hidden)),
        zoom=_segments(shown, _total(hidden)) if dominant else [],
        caption=f"The other {percent(rest)}, enlarged" if dominant else "",
        more=more,
        more_y=139 if dominant else 198,
        legend=_legend(shown, 3, 167) if dominant else _legend(shown, 2, 125),
    )


def _total(items: Sequence[Language]) -> float:
    return sum(language.percent for language in items)


def _colors(language: Language) -> tuple[str, str]:
    return language.color, for_dark(language.color)


def _segments(items: Sequence[Language], remainder: float, gap: int = 2) -> list[Segment]:
    """Split the card's width by share. The remainder gets a neutral segment."""
    parts = [(language.percent, _colors(language)) for language in items]
    if remainder > 0:
        parts.append((remainder, (None, None)))
    minimum = 3
    total = sum(share for share, _ in parts) or 1
    # Every part gets the minimum, the space that is left is split by share
    free = WIDTH - gap * (len(parts) - 1) - minimum * len(parts)
    segments, x = [], float(LEFT)
    for share, (light, dark) in parts:
        width = minimum + free * share / total
        segments.append(Segment(round(x, 2), round(width, 2), light, dark))
        x += width + gap
    return segments


def _legend(items: Sequence[Language], columns: int, top: float) -> list[LegendItem]:
    dot, space, min_gap = 14, 6, 10
    for length in range(18, 3, -1):
        labels = [(shorten(x.name, length), percent(x.percent)) for x in items]
        widths = [
            max(
                (
                    dot + text_width(n, 12) + space + text_width(p, 12)
                    for n, p in labels[c::columns]
                ),
                default=0,
            )
            for c in range(columns)
        ]
        if sum(widths) + min_gap * (columns - 1) <= WIDTH:
            break
    edges = spread(widths)
    return [
        LegendItem(edges[i % columns], top + 25 * (i // columns), name, share, *_colors(language))
        for i, (language, (name, share)) in enumerate(zip(items, labels, strict=True))
    ]
