# Squawk 0496: The repository URL has three copies and nothing keeps them in step

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-10
**Completed**: —

## Report
Sortie 26 added a third copy of the project repository URL. A comment names the other two, but no test checks that they agree, so a repository move would update one and leave the About page's links (or the OpenRouter attribution) stale.

## Evidence
- `the_one/about.py:27` — `REPO_URL = "https://github.com/msieurthenardier/the-one"`
- `packaging/product.toml:10` — `homepage = "https://github.com/msieurthenardier/the-one"`
- `the_one/llm/openrouter_provider.py:56` — `_APP_URL = "https://github.com/msieurthenardier/the-one"`

## Corrective Action

## Verification
A unit test asserts the three values are equal, and fails when one is edited.

## Sign-Off
