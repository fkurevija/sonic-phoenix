# Language hint files

Every file in `config/language_hints/*.json` (not in this `examples/` folder) is loaded automatically at pipeline run time. The filename (minus `.json`) becomes the target language folder name under `SORTED_ROOT`. To activate a language, copy the matching example up one directory:

```bash
# macOS / Linux
cp config/language_hints/examples/English.json config/language_hints/English.json
cp config/language_hints/examples/Hindi.json   config/language_hints/Hindi.json

# Windows (PowerShell)
Copy-Item config/language_hints/examples/English.json config/language_hints/English.json
Copy-Item config/language_hints/examples/Hindi.json   config/language_hints/Hindi.json
```

Edit the copies — **do not edit the examples**, they are overwritten by `git pull`.

## What each field does

| Field        | Consumed by                              | Semantics |
|--------------|------------------------------------------|-----------|
| `artists`    | 03A, 03B, 03D, absolute_zero, common_sense | Case-insensitive substring match on the artist folder name. Use this for canonical artist names ("arijit singh", "metallica"). |
| `dna`        | 03D                                       | Token-level match — the artist name is whitespace-split and each token is compared exactly. Use this for surname roots ("sheeran", "khan") that identify a language even in unfamiliar artist names. |
| `keywords`   | 03A, 03B, 03D, absolute_zero, common_sense | Case-insensitive substring match on the artist folder name. Use this for generic keywords ("bollywood", "reggaeton", "metal") that mark a language. |
| `lang_codes` | 03D                                       | langdetect language codes this profile accepts. Used as a tiebreaker when the NLP classifier also has an opinion. |

## Starting from scratch

The cheapest way to bootstrap a hint file for a new language is:

1. Run Phase 1 → Phase 2 end to end. You'll get a bunch of artist folders under `Sorted/Unidentified/Audit_Needed/`.
2. `ls Sorted/Unidentified/Audit_Needed/` and eyeball which artists belong to the language you want to add.
3. Create `config/language_hints/<Language>.json` with just those artist names in the `artists` list.
4. Re-run `python absolute_zero_sort.py` — matched artists get moved, unmatched ones stay in place.
5. Iterate: add more artists / keywords until everything you care about is classified.

## Other optional files

- `merge_groups.json` — read by `03F_reorganize_binary.py --merge-languages`. Specifies which language buckets should be unified (Hindi + Urdu + Punjabi → Hindi).
- `genres.json` — read by `05C_confidence_auditor.py`. Maps language name to a list of expected ID3 genre substrings for scoring audit confidence.
- `artist_map.json` — read by `03A_consolidate_by_artist.py`. Canonicalises feature-credited artists (e.g. "Akon feat Eminem" → "Akon").
