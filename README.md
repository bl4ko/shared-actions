# Shared-actions

This repository contains shared github actions that can be used across multiple repositories.

## comment-ratchet

Code comments are banned; `.comment-baseline.json` holds the per-file count of existing ones, which may only go down.

```yaml
      - uses: actions/checkout@<sha> # v7
      - uses: bl4ko/shared-actions/comment-ratchet@<sha> # main
```

Local: `uv run --no-project --with tree-sitter-language-pack==1.28.0 python comment-ratchet/comments.py {list|stats|check|update|strip}`. Directives (`renovate:`, `nolint`, `go:build`, pin version comments, ...) are not counted. Extra skip globs go in `.commentignore`.

## lint

```yaml
on:
  pull_request:
    types: [opened, synchronize, reopened, edited]
  push:
    branches: [main]
jobs:
  lint:
    uses: bl4ko/shared-actions/.github/workflows/lint.yml@<sha> # main
```

One job in ci-tools on the changed files: pre-commit, `policy-check` (banned tools, paths and images; `timeout-minutes` and `concurrency` on workflows; PR title), actionlint and zizmor. New workflow files only on push and for bot authors. `exclude`, `pip-allow` and `bot-authors` go in `.github/policy-check.json`, read from the base commit. `runs-on` defaults to `<repo>-runner`. Comments are not checked here: add comment-ratchet as its own step.
