# Workspace Guidelines

These are the operating principles the pipeline was built around. They are
written for any contributor (human or AI) working on the repo.

1. **NO DELETION WITHOUT EXPLICIT CONFIRMATION.** Source audio files must
   never be deleted automatically. Even when a file is computationally
   proven to be a duplicate, it must first be moved to the staging area at
   `<DUPLICATES_STAGING>` (defaults to `<repo>/Duplicates_Staging/`, see
   `config.py`). Wait for the user to explicitly approve deletion.
2. **Always log decisions.** Every time a new rule/decision is reached or
   a non-trivial issue is hit, document it in `decisions_and_issues.md`.
3. **Execution context.** All scripts, logs, and machine-generated
   artifacts must live inside the repo directory or under `<DATA_DIR>`
   (defaults to `<MUSIC_ROOT>/.data/`). Never write working state into the
   user's actual music hierarchy.
