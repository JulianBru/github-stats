import asyncio
import json
import xml.etree.ElementTree as ET

import httpx
import pytest

from github_stats.client import GitHubClient, GitHubError
from github_stats.config import Config, ConfigError
from github_stats.render import CARDS, render, write_cards
from github_stats.state import fill_from_last_run
from github_stats.stats import Language, Stats, collect


def repo(name, stars=0, forks=0, **languages):
    return {
        "nameWithOwner": name,
        "stargazers": {"totalCount": stars},
        "forkCount": forks,
        "languages": {
            "edges": [
                {"size": size, "node": {"name": lang, "color": None}}
                for lang, size in languages.items()
            ]
        },
    }


class FakeGitHub:
    """Answers like the GitHub API, with two pages of owned repositories."""

    def __init__(self):
        self.owned = [
            [repo("me/a", 3, 1, Lua=900, HTML=50), None],
            [repo("me/b", 1, 0, Lua=50)],
        ]
        self.contributed = [[repo("org/c", 10, 5, Go=1000), repo("me/a", 3, 1, Lua=900, HTML=50)]]
        self.not_ready = {}
        self.requests = []

    def __call__(self, request):
        path = request.url.path
        self.requests.append(path)
        if path == "/graphql":
            return self.graphql(json.loads(request.content))
        name = path.removeprefix("/repos/").rsplit("/", 2)[0]
        if path.endswith("/traffic/views"):
            if name.startswith("org/"):
                return httpx.Response(403, json={"message": "Must have push access"})
            return httpx.Response(200, json={"count": 7, "views": []})
        if self.not_ready.get(name, 0) > 0:
            self.not_ready[name] -= 1
            return httpx.Response(202, json={})
        if name == "me/b":
            return httpx.Response(204)
        weeks = [{"w": 0, "a": 10, "d": 5, "c": 1}, {"w": 1, "a": 1, "d": 0, "c": 1}]
        return httpx.Response(
            200,
            json=[
                {"author": {"login": "me"}, "weeks": weeks},
                {"author": {"login": "other"}, "weeks": weeks},
                {"author": None, "weeks": weeks},
            ],
        )

    def graphql(self, body):
        query = body["query"]
        if "contributionYears" in query:
            viewer = {
                "login": "me",
                "name": None,
                "contributionsCollection": {"contributionYears": [2026, 2025]},
            }
        elif "y2025" in query:
            viewer = {
                f"y{year}": {"contributionCalendar": {"totalContributions": count}}
                for year, count in ((2025, 4), (2026, 6))
            }
        else:
            pages = self.contributed if "repositoriesContributedTo" in query else self.owned
            index = int(body["variables"]["after"] or 0)
            viewer = {
                "repos": {
                    "pageInfo": {
                        "hasNextPage": index + 1 < len(pages),
                        "endCursor": str(index + 1),
                    },
                    "nodes": pages[index],
                }
            }
        return httpx.Response(200, json={"data": {"viewer": viewer}})


def run_collect(handler, **config):
    async def go():
        transport = httpx.MockTransport(handler)
        async with GitHubClient("token", transport=transport, base_delay=0) as client:
            return await collect(client, Config(token="token", **config))

    return asyncio.run(go())


def test_collects_and_deduplicates_all_repositories():
    stats = run_collect(FakeGitHub())
    assert stats.name == "me"
    assert (stats.repositories, stats.stars, stats.forks) == (3, 14, 6)
    assert stats.views == 14
    assert stats.lines_changed == 32
    assert stats.lines_complete
    assert stats.contributions_by_year == {2025: 4, 2026: 6}
    assert stats.contributions == 10
    assert [(x.name, x.percent) for x in stats.languages] == [
        ("Go", 50.0),
        ("Lua", 47.5),
        ("HTML", 2.5),
    ]


def test_filters():
    github = FakeGitHub()
    stats = run_collect(
        github,
        owned_only=True,
        excluded_repos=frozenset({"me/b"}),
        excluded_languages=frozenset({"html"}),
    )
    assert stats.repositories == 1
    assert [(x.name, x.percent) for x in stats.languages] == [("Lua", 100.0)]
    assert not any("org/c" in path for path in github.requests)


def test_waits_for_line_counts():
    github = FakeGitHub()
    github.not_ready = {"me/a": 3}
    assert run_collect(github).lines_changed == 32


def test_reports_incomplete_line_counts_without_naming_the_repository(caplog):
    github = FakeGitHub()
    github.not_ready = {"me/a": 1000}
    stats = run_collect(github)
    assert not stats.lines_complete
    assert stats.lines_changed == 16
    assert "1 of 3" in caplog.text
    assert "me/a" not in caplog.text


def test_incomplete_line_count_falls_back_to_last_run(tmp_path):
    path = tmp_path / "generated" / "state.json"
    partial = Stats("me", lines_changed=1, lines_complete=False)
    assert fill_from_last_run(partial, path).lines_changed == 1
    fill_from_last_run(Stats("me", lines_changed=500), path)
    assert fill_from_last_run(partial, path).lines_changed == 500


def test_expired_token():
    with pytest.raises(GitHubError, match="expired"):
        run_collect(lambda request: httpx.Response(401, json={}))


def test_network_errors_do_not_leak_urls():
    def fail(request):
        raise httpx.ConnectError(f"failed: {request.url}")

    with pytest.raises(GitHubError) as error:
        run_collect(fail)
    assert "api.github.com" not in str(error.value)


def test_config_from_env():
    config = Config.from_env(
        {"ACCESS_TOKEN": "t", "EXCLUDED": "Me/A, me/b,", "EXCLUDE_FORKED_REPOS": "true"}
    )
    assert config.excluded_repos == {"me/a", "me/b"}
    assert config.excluded_languages == frozenset()
    assert config.owned_only
    assert "'t'" not in repr(config)
    assert not Config.from_env({"ACCESS_TOKEN": "t", "EXCLUDE_FORKED_REPOS": "False"}).owned_only
    with pytest.raises(ConfigError):
        Config.from_env({"ACCESS_TOKEN": ""})


@pytest.mark.parametrize("card", CARDS)
@pytest.mark.parametrize("languages", [(), (Language("C<&>", "#fff", 1, 100.0),)])
def test_cards_are_valid_xml(card, languages):
    ET.fromstring(render(card, Stats(r'<"\1&', languages=languages)))


def test_write_cards(tmp_path):
    write_cards(Stats("me"), tmp_path / "out")
    assert {path.name for path in (tmp_path / "out").iterdir()} == set(CARDS)
