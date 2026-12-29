"""Settings, read from the environment."""

from collections.abc import Mapping
from dataclasses import dataclass, field


class ConfigError(Exception):
    """A required setting is missing."""


def _split(value: str | None) -> frozenset[str]:
    return frozenset(x.strip().lower() for x in (value or "").split(",") if x.strip())


@dataclass(frozen=True)
class Config:
    token: str = field(repr=False)
    excluded_repos: frozenset[str] = frozenset()
    excluded_languages: frozenset[str] = frozenset()
    owned_only: bool = False

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Config":
        token = env.get("ACCESS_TOKEN", "").strip()
        if not token:
            raise ConfigError("ACCESS_TOKEN is not set. Add a personal access token as a secret.")
        return cls(
            token=token,
            excluded_repos=_split(env.get("EXCLUDED")),
            excluded_languages=_split(env.get("EXCLUDED_LANGS")),
            owned_only=env.get("EXCLUDE_FORKED_REPOS", "").strip().lower() not in ("", "false"),
        )
