# AGENTS.md

This file provides guidance to AI coding assistants working with this repository.

## Repository Overview

This is a Service Catalog demo built with Infrahub and Streamlit that allows users to request and manage network services through a web portal. The application demonstrates how to build a service factory on top of a source of truth system, with automated resource allocation (VLANs, IP prefixes, ports) and service lifecycle management.

## Project Structure

@dev/knowledges/architecture.md

## Getting Started

@dev/guides/getting-started.md

## Development Guides

@dev/guides/

## Development Guidelines

@dev/guidelines/

## Domain Knowledge

@dev/knowledges/

## Custom Commands

@dev/commands/

## Quick Reference

### Install Dependencies

```bash
uv sync
```

### Format Code

```bash
invoke format
```

### Run Linting

```bash
invoke lint
```

### Run Tests

```bash
uv run invoke test                          # unit + integration
uv run invoke test-unit                     # no Docker
uv run invoke test-integration              # requires Docker; --tier=core default
uv run invoke test-integration --tier=full  # adds the extended tier
```

### Run the Backstage Portal

```bash
invoke backstage-install                 # once
invoke backstage-build && invoke start   # as part of the stack
invoke backstage                         # or as a dev server, hot reload
invoke backstage-test
```

See `dev/guides/backstage.md`. The `backstage/` workspace is Node/TypeScript
with its own yarn, prettier and eslint; `invoke lint` does not cover it.

The Infrahub integration comes from the infrahub-backstage packages on npm
(`@opsmill/backstage-plugin-catalog-backend-module-infrahub`,
`-scaffolder-backend-module-infrahub` and `-catalog-module-infrahub`). The
panels that read this demo's schema and the `/racks` page are in
`backstage/plugins/infrahub-panels`. `packages/app` and `packages/backend` hold
only Otter-net's own branding and the lines that install them. The portal is
branded as Otter-net, the demo's fictional ISP. The brand colours are in
`packages/app/src/modules/theme/brand.ts`, and the panels take their colours
from the MUI palette.

### Seed the Business Impact Demo

```bash
uv run invoke seed   # after invoke init; needs INFRAHUB_ADDRESS and INFRAHUB_API_TOKEN
```

Describes the check, generator, artifact definitions and stored queries in Infrahub, creates twelve services with customers and tiers, runs the generator for each, gives the three Paris Gold services a second path, and opens three maintenance proposed changes (Paris router 1, which the redundancy check passes; Brussels switch 1, which it blocks; New York router 1, which it passes). The data feeds the Planned maintenance, Single points of failure, Customer notification and Cost of service pages and the redundancy check, which applies each tier's `min_paths` rule. The repository is imported from the committed `main`, so the feature must be on `main` first.

### Validate Schemas

```bash
uv run infrahubctl schema check schemas/
```

### Validate Before Committing

Always run `uv run invoke format lint` and confirm it passes without errors before considering any change complete. Fix all reported issues (YAML lint, ruff, mypy, rumdl) before moving on. When modifying documentation files under `docs/`, also run `vale` on the changed files to catch style violations (branded terms, sentence case headings). If new proper nouns appear in headings, add them to `.vale/styles/Infrahub/sentence-case.yml` exceptions.

### Running CLI Tools

All Python CLI tools (e.g., `infrahubctl`, `pytest`, `invoke`) must be run via `uv run` to ensure they use the project's virtual environment. Never call them directly.
