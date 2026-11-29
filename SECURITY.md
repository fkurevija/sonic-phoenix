# Security notes for this fork

Forked from `drajb/sonic-phoenix`. The community hub scanner flagged 10 findings. This fork addresses them as follows:

- **dump_all_env (high)** - `scripts/preflight.sh` no longer uses `printenv`; it reads only `MUSIC_ROOT` explicitly.
- **git_clone** - SKILL.md no longer instructs the agent to clone at runtime; use a pre-cloned copy.
- **hardcoded_ip_port** - Spotify callback now uses `localhost` instead of a hardcoded IP.
- **path_traversal** - repo root resolution uses `dirname` rather than `cd ../..`.
- **other_agent_config_ref** - hook docs no longer reference `.claude/settings.json`.

Residual risk: four destructive utility scripts (`05D_force_delete_residue.py`, `05F_final_scrub.py`, `total_scrub.py`, `absolute_zero_sort.py`) can delete files. `hooks/safety-guard.sh` warns, but does not block. Review and confirm before running them.
