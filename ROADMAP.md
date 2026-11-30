# Roadmap

## Blissful job trigger for in-place enrichment (future, not implemented)

**Decision:** the next enrichment implementation is **apply-in-place** — no `Sorted` tree, no copies, no publish-back step. It reads Lidarr metadata as the primary identity source, writes tags/embedded art/lyrics directly to the files where they already live, and uses AcoustID as a fallback for files Lidarr cannot map. Leaving Blissful itself untouched is the current default.

### Why this is a roadmap item rather than current behavior

Blissful is a focused Lidarr gap-fill bridge: it polls `importFailed`, downloads via yt-dlp, tags from Lidarr metadata, and links tracks with ManualImport. Its container already has the Lidarr API configuration, AcoustID keys, and `fpcalc`, and it exposes a local job server on port `7373`. That makes it a natural **control surface** for enrichment, but not a good place to relocate the whole music pipeline:

- A 25k-file Shazam/iTunes/LrcLib pipeline would widen the blast radius of a bug in a container that also performs gap-fill imports.
- Shazam is network/rate-limit sensitive and would compete with yt-dlp downloads for bandwidth and IP reputation.
- The image would need Python 3.12 plus `shazamio` and related packages verified; iterating inside a container is slower and riskier than running standalone host scripts.
- For Lidarr-managed files, Lidarr metadata is a better and cheaper identity source than Shazam anyway.

### Proposed integration shape

Keep the enrichment logic standalone on the host, and add only a thin trigger to Blissful later:

1. **Standalone enricher (standalone skill/host venv):** Lidarr API → artist/album/title/year/track → write tags and sidecars/embedded art in place at original paths. AcoustID fallback for unmatched paths using the existing key configuration; no Shazam-first pass for managed files.
2. **Thin Blissful job:** expose an explicit job through the existing local job server (`http://127.0.0.1:7373/api/jobs`) that invokes the host-side enricher with a scope such as album ID or artist path. Dry-run by default; mutation requires an explicit apply flag, matching Blissful's current safety model.
3. **Reuse, don't duplicate:** Lidarr API credentials and AcoustID keys stay in Blissful's configuration and are passed by reference. Never print key values. Use the container-native path `/media/Music/...`, which maps 1:1 to host `/mnt/Storage/Music/...`; do not pass a host prefix into container-invoked commands.
4. **Resumability and reporting:** job state/report files remain with the standalone tool; Blissful only records job status and the report path, so a failed or partial run can be inspected and resumed.

### Open questions before implementing

- Whether the container should invoke a host-side script (mounted read-only wrapper) or whether the job server should only enqueue work for a host-side poller. Prefer the latter if it avoids granting the container broad execute access.
- How to prevent overlap with active `yt-dlp` gap-fill jobs and Lidarr imports; likely a simple job lock plus "no apply while gap-fill is active" gate.
- Whether sidecar lyrics/art should be written next to original files (media-player friendly) or embedded only (fewer files, no sidecar clutter).
- Keep gap-fill and enrichment manual/explicit — no automatic scheduling without a separate decision.

### Explicit non-goals for this item

- Moving the Shazam bulk-identification pipeline into the Blissful image.
- Reintroducing a `Sorted` tree, hardlink staging, or a publish-back/copy step.
- Automating cookie export or other yt-dlp credential handling; that remains a manual user decision.
