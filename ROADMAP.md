# Roadmap

## Blissful job trigger for in-place enrichment (future, not implemented)

The standalone apply-in-place enricher (`enrich_in_place.py`) is implemented and is the
recommended path for a Lidarr-managed library: it reads Lidarr metadata, writes tags and
embedded art directly to original paths, and uses AcoustID as a fallback. It creates no
`Sorted` tree, no copies, and no publish-back step. Blissful itself remains untouched.

The only open integration item is a **thin job trigger** from Blissful's existing local job
server (`http://127.0.0.1:7373/api/jobs`) to the standalone enricher.

### Proposed integration

- Add an explicit job that invokes the host-side enricher with a scope (album ID, artist ID,
  or path). Dry-run by default; mutation requires an explicit apply flag, matching Blissful's
  current safety model.
- Prefer a host-side poller or mounted read-only wrapper over granting the container broad
  execute access. Keep enrichment logic out of the Blissful image.
- Reuse Lidarr API credentials and AcoustID keys by reference; never print key values.
  Lidarr paths are container-native `/media/Music/...` and map 1:1 to host
  `/mnt/Storage/Music/...`; do not pass a host prefix into container-invoked commands.
- Keep job state and reports with the standalone tool; Blissful records only job status and
  the report path so a partial run can be inspected and resumed.

### Open questions

- How to prevent overlap with active yt-dlp gap-fill jobs and Lidarr imports (likely a job
  lock plus a "no apply while gap-fill is active" gate).
- Whether sidecar lyrics should remain next to original files or be embed-only in a future
  variant.
- Keep gap-fill and enrichment manual/explicit — no automatic scheduling without a separate
  decision.

### Explicit non-goals

- Moving the Shazam bulk-identification pipeline into the Blissful image.
- Reintroducing a `Sorted` tree, hardlink staging, or a publish-back/copy step.
- Automating cookie export or other yt-dlp credential handling.
