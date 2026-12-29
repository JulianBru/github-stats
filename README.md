# GitHub Stats

Your GitHub numbers as two images for your profile, private repositories
included. GitHub Actions redraws them every night, so there is no server to run.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="generated/overview.svg#gh-dark-mode-only">
  <img src="generated/overview.svg" alt="Contributions, lines changed, repositories, stars, forks and views" width="400">
</picture>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="generated/languages.svg#gh-dark-mode-only">
  <img src="generated/languages.svg" alt="Languages by file size" width="400">
</picture>

## Setup

1. Create a copy of this repository with **Use this template**, or push it to a
   new repository of your own.
2. Create a [classic personal access token](https://github.com/settings/tokens/new)
   with the scopes `read:user` and `repo`.
3. Save it as the [repository secret](../../settings/secrets/actions) `ACCESS_TOKEN`.
4. Run **Generate Stats Images** once from the [Actions tab](../../actions).
   After that it updates every night.

Then add the images to your profile README. Replace `USERNAME` with your name:

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/USERNAME/github-stats/master/generated/overview.svg#gh-dark-mode-only">
  <img src="https://raw.githubusercontent.com/USERNAME/github-stats/master/generated/overview.svg" alt="GitHub statistics" width="400">
</picture>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/USERNAME/github-stats/master/generated/languages.svg#gh-dark-mode-only">
  <img src="https://raw.githubusercontent.com/USERNAME/github-stats/master/generated/languages.svg" alt="Languages" width="400">
</picture>
```

Links to the images from older versions of this project keep working.

## Options

| Name | Where | Effect |
| --- | --- | --- |
| `EXCLUDED` | Secret | Repositories to skip, as `owner/name`, separated by commas |
| `EXCLUDED_LANGS` | Secret | Languages to skip, separated by commas |
| `EXCLUDE_FORKED_REPOS` | [Workflow](.github/workflows/generate.yml) | `true` counts only repositories you own |

## Good to know

- Workflow logs of a public repository are public, so the code does not log
  repository names, URLs or API responses.
- GitHub counts changed lines in the background. If it has not finished for
  every repository, the card keeps the last complete number, which is stored in
  `generated/state.json`.
- Views cover the last 14 days and only repositories you can push to.
- GitHub disables scheduled workflows after 60 days without a commit. You can
  enable them again in the Actions tab.

## Development

Requires Python 3.12 or newer.

```sh
pip install -e ".[dev]"
pytest
ACCESS_TOKEN=... python -m github_stats --output /tmp/stats
```

## Credits

Based on [jstrieb/github-stats](https://github.com/jstrieb/github-stats) by Jacob
Strieb. Licensed under the [GPL 3.0](LICENSE).
