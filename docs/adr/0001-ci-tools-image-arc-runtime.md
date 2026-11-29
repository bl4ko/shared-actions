# 1. ci-tools image runs as UID 1001 with a Docker client only

## Status

Accepted

## Context

`ci-image/Dockerfile` builds `ghcr.io/bl4ko/ci-tools`, the container image for ARC job pods. The ARC runner hook templates (gitops-home `cicd/resources/arc-runners/values-*-runner.yaml`) harden job pods with `runAsUser: 1001`. Image builds in CI go to a remote BuildKit, not to a Docker daemon in the pod.

## Decision

- The image creates user and group `runner` with UID/GID 1001 and ends with `USER 1001`, matching the pod `runAsUser`, so files in the shared workspace keep one owner.
- The image ships only the static `docker` client binary and the `docker-buildx` CLI plugin, no daemon; builds use buildx against the remote BuildKit.

## Consequences

- Tools that write to `$HOME` or `~/.local` fail under UID 1001; jobs use `/tmp` paths.
- A change of the ARC pod `runAsUser` must change the UID in `ci-image/Dockerfile` too.
- Jobs that need a local Docker daemon cannot use this image.
