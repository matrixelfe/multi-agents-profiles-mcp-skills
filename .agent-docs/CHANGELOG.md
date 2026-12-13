# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- `English-Only Context, Config & Maintenance Policy` in `AGENTS.md` requiring all model-facing context, global/repo `AGENTS.md`, `.agent-docs/`, `CHANGELOG.md`, system prompts, model-switch notices, configs, skills, and PMB/OpenChamber memory entries to be written and maintained in concise technical English.
- QA test suite `tests/test_english_context_policy.py` verifying English-only enforcement, absence of Spanish boilerplate, and zero secrets across `AGENTS.md` and documentation/memory skills.

### Changed
- Updated `project-docs`, `project-changelog` (including `skills/custom/` mirrors), and `pmb-memory` skills to require concise technical English and replaced Spanish changelog boilerplate with English.
