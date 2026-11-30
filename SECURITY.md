# Security notes for this fork

Forked from `drajb/sonic-phoenix`. The community hub scanner flagged 10 findings. This fork addresses them as follows:

- **dump_all_env (high)** - `scripts/preflight.sh` no longer uses `printenv`; it reads only `MUSIC_ROOT` explicitly.
- **git_clone** - SKILL.md no longer instructs the agent to clone at runtime; use a pre-cloned copy.
- **hardcoded_ip_port** - Spotify callback now uses `localhost` instead of a hardcoded IP.
- **path_traversal** - repo root resolution uses `dirname` rather than `cd ../..`.
- **other_agent_config_ref** - hook docs no longer reference `.claude/settings.json`.

Residual risk: destructive legacy utilities moved to `archive/` can delete files. `hooks/safety-guard.sh` warns, but does not block. Review and confirm before running anything from the archive.

## Hardening pass 2

- Atomic JSON writes via `pipeline_utils.atomic_write_text` / `atomic_write_json`.
- Incremental SHA-256 hashing keyed by `mtime_ns` + size (`hash_timestamps.json`).
- Shazam failures are persisted with a cooldown instead of being retried every run.
- iTunes/LrcLib/artwork responses are cached under `.data/network_cache`.
- Spotify token cache is chmodded to `0o600`; OAuth scopes narrowed.
- Destructive scripts require `--confirm` or `SONIC_PHOENIX_CONFIRM=1`.
- Canonical scripts configure structured logging to `.data/logs/pipeline.log`.

## Hardening pass 3

- Default workflow is in-place enrichment (`enrich_in_place.py`); no `Sorted` tree, copies, or publish-back in the supported path.
- Per-file state, tag backups, and read-after-write verification for in-place changes; interrupted runs resume instead of guessing.
- Cross-process advisory locks around shared JSON state (`pipeline_state`, `origin_map`, `events`, Shazam results).
- Structured JSONL events with key/token/secret/password redaction, plus `metrics.py` for summaries.
- Retry/backoff and file-backed circuit breakers for Shazam, Lidarr, artwork, and lyrics calls; Shazam concurrency adapts per chunk.
- Lidarr API keys come from `LIDARR_API_KEY` or an explicitly configured `LIDARR_CONFIG_PATH`; no host-specific secret path is embedded in the repo.
- Automated `unittest` suite and CI syntax checks; historical scripts moved to `archive/`.
- Set `.env` to mode `600` in `setup.sh`; never commit credentials.
