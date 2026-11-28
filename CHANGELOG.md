# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-11-28

### Fixed

- Project URLs now point at the published repository
  (`github.com/immutabilityjuniper/upcheck`) instead of placeholder links.

## [0.1.0] - 2026-11-26

### Added

- `upcheck` CLI and library: check direct dependencies against a target Python
  version, ABI and platform.
- Wheel tag matching for CPython (`cp3XX`), stable ABI (`abi3`), free-threaded
  builds (`cp3XXt`, `abi3t`), and pure-Python wheels.
- Platform matching for `win_arm64`, `win_amd64`, manylinux/musllinux and macOS
  (including `universal2`).
- Requirement discovery from `pyproject.toml` and pip requirements files, with
  environment-marker filtering.
- Human-readable and `--json` reports, exit code `1` on blockers.
- Suggestions pointing at the newest release that does ship a compatible wheel.
