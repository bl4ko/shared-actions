# Shared-actions

This repository contains shared github actions that can be used across multiple repositories.

## comment-ratchet

Code comments are banned; `.comment-baseline.json` holds the per-file count of existing ones, which may only go down.

```yaml
      - uses: actions/checkout@<sha> # v7
      - uses: bl4ko/shared-actions/comment-ratchet@<sha> # main
```

Local: `uv run --no-project --with tree-sitter-language-pack==1.28.0 python comment-ratchet/comments.py {list|stats|check|update|strip}`. Directives (`renovate:`, `nolint`, `go:build`, pin version comments, ...) are not counted. Extra skip globs go in `.commentignore`.
