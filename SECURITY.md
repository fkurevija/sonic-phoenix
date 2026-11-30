# Security notes for this fork

Forked from `drajb/sonic-phoenix`. The community hub scanner flagged 10 findings. This fork addresses them as follows:

- **dump_all_env (high)** - `scripts/preflight.sh` no longer uses `printenv`; it reads only `MUSIC_ROOT` explicitly.
- **git_clone** - SKILL.md no longer instructs the agent to clone at runtime; use a pre-cloned copy.
- **hardcoded_ip_port** - Spotify callback now uses `localhost` instead of a hardcoded IP.
- **path_traversal** - repo root resolution uses `dirname` rather than `cd ../..`.
- **other_agent_config_ref** - hook docs no longer reference `.claude/settings.json`.

Residual risk: four destructive utility scripts (`05D_force_delete_residue.py`, `05F_final_scrub.py`, `total_scrub.py`, `absolute_zero_sort.py`) can delete files. `hooks/safety-guard.sh` warns, but does not block. Review and confirm before running them.

## Hardening pass 2

- Atomic JSON writes via `pipeline_utils.atomic_write_text` / `atomic_write_json`.
- Incremental SHA-256 hashing keyed by `mtime_ns` + size (`hash_timestamps.json`).
- Shazam failures are persisted with a cooldown instead of being retried every run.
- iTunes/LrcLib/artwork responses are cached under `.data/network_cache`.
- Spotify token cache is chmodded to `0o600`; OAuth scopes narrowed.
- Destructive scripts require `--confirm` or `SONIC_PHOENIX_CONFIRM=1`.
- Canonical scripts configure structured logging to `.data/logs/pipeline.log`.
