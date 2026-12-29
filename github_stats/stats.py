"""Collect the statistics that the cards show."""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from .client import GitHubClient, GitHubError
from .config import Config

log = logging.getLogger(__name__)

FALLBACK_COLOR = "#8b949e"

_REPO_FIELDS = """
  pageInfo { hasNextPage endCursor }
  nodes {
    nameWithOwner
    stargazers { totalCount }
    forkCount
    languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
      edges { size node { name color } }
    }
  }
"""

OWNED_REPOS = f"""
query ($after: String) {{
  viewer {{
    repos: repositories(
      first: 100, after: $after, isFork: false, orderBy: {{field: UPDATED_AT, direction: DESC}}
    ) {{ {_REPO_FIELDS} }}
  }}
}}
"""

CONTRIBUTED_REPOS = f"""
query ($after: String) {{
  viewer {{
    repos: repositoriesContributedTo(
      first: 100, after: $after, includeUserRepositories: false,
      orderBy: {{field: UPDATED_AT, direction: DESC}},
      contributionTypes: [COMMIT, PULL_REQUEST, REPOSITORY, PULL_REQUEST_REVIEW]
    ) {{ {_REPO_FIELDS} }}
  }}
}}
"""

PROFILE = """
query { viewer { login name contributionsCollection { contributionYears } } }
"""


@dataclass(frozen=True)
class Language:
    name: str
    color: str
    size: int
    percent: float


@dataclass(frozen=True)
class Stats:
    name: str
    stars: int = 0
    forks: int = 0
    repositories: int = 0
    views: int = 0
    lines_changed: int = 0
    contributions_by_year: dict[int, int] = field(default_factory=dict)
    languages: tuple[Language, ...] = ()
    #: False if GitHub had not finished counting the lines of every repository.
    lines_complete: bool = True

    @property
    def contributions(self) -> int:
        return sum(self.contributions_by_year.values())


async def collect(client: GitHubClient, config: Config) -> Stats:
    profile = (await client.graphql(PROFILE))["viewer"]
    years = profile["contributionsCollection"]["contributionYears"]

    repos, contributions = await asyncio.gather(
        _repositories(client, config), _contributions(client, years)
    )
    names = list(repos)
    views, lines = await asyncio.gather(
        asyncio.gather(*(_views(client, name) for name in names)),
        asyncio.gather(*(_lines_changed(client, name, profile["login"]) for name in names)),
    )
    missing = lines.count(None)
    if missing:
        log.warning("GitHub has no line counts yet for %d of %d repositories", missing, len(names))

    return Stats(
        name=profile["name"] or profile["login"],
        stars=sum(repo["stargazers"]["totalCount"] for repo in repos.values()),
        forks=sum(repo["forkCount"] for repo in repos.values()),
        repositories=len(repos),
        views=sum(views),
        lines_changed=sum(n for n in lines if n is not None),
        lines_complete=not missing,
        contributions_by_year=contributions,
        languages=_languages(repos.values(), config.excluded_languages),
    )


async def _repositories(client: GitHubClient, config: Config) -> dict[str, dict[str, Any]]:
    queries = [OWNED_REPOS] if config.owned_only else [OWNED_REPOS, CONTRIBUTED_REPOS]
    pages = await asyncio.gather(*(_all_pages(client, query) for query in queries))
    return {
        repo["nameWithOwner"]: repo
        for nodes in pages
        for repo in nodes
        if repo["nameWithOwner"].lower() not in config.excluded_repos
    }


async def _all_pages(client: GitHubClient, query: str) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    after = None
    while True:
        page = (await client.graphql(query, after=after))["viewer"]["repos"]
        # GitHub returns null for repositories the token may not read
        nodes += [node for node in page["nodes"] if node]
        if not page["pageInfo"]["hasNextPage"]:
            return nodes
        after = page["pageInfo"]["endCursor"]


async def _contributions(client: GitHubClient, years: list[int]) -> dict[int, int]:
    if not years:
        return {}
    fields = "\n".join(
        f'y{year}: contributionsCollection(from: "{year}-01-01T00:00:00Z", '
        f'to: "{year + 1}-01-01T00:00:00Z") {{ contributionCalendar {{ totalContributions }} }}'
        for year in map(int, years)
    )
    viewer = (await client.graphql(f"query {{ viewer {{ {fields} }} }}"))["viewer"]
    return {
        year: viewer[f"y{year}"]["contributionCalendar"]["totalContributions"]
        for year in sorted(years)
    }


async def _views(client: GitHubClient, repo: str) -> int:
    """Page views of the last 14 days. Needs push access, otherwise 0."""
    try:
        traffic = await client.rest(f"/repos/{repo}/traffic/views")
    except GitHubError:
        return 0
    return (traffic or {}).get("count", 0)


async def _lines_changed(client: GitHubClient, repo: str, login: str) -> int | None:
    """Lines the user added and deleted, or None if GitHub could not say."""
    try:
        contributors = await client.rest(f"/repos/{repo}/stats/contributors")
    except GitHubError:
        return None
    return sum(
        week["a"] + week["d"]
        for contributor in contributors or []
        if (contributor.get("author") or {}).get("login") == login
        for week in contributor["weeks"]
    )


def _languages(repos: Any, excluded: frozenset[str]) -> tuple[Language, ...]:
    sizes: dict[str, int] = {}
    colors: dict[str, str] = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name.lower() in excluded:
                continue
            sizes[name] = sizes.get(name, 0) + edge["size"]
            colors[name] = edge["node"]["color"] or FALLBACK_COLOR
    total = sum(sizes.values()) or 1
    ranked = sorted(sizes.items(), key=lambda item: item[1], reverse=True)
    return tuple(Language(name, colors[name], size, 100 * size / total) for name, size in ranked)
