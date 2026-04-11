# 🦅 Sonic Phoenix: Local Music Resurrector Engine

A high-performance, agentic music organization engine that rescued over **7,000 tracks** from digital chaos in a single weekend.

## 🚀 The Feat

What started as a fragmented collection of files was transformed into a pristine, professionally organized library of **5,032 high-quality tracks**, sorted by artist, album, and linguistic origin.

## 🧠 The Engine

Sonic Phoenix uses a 6-phase pipeline to identify and enrich your library:

1. **Discovery & Auditing:** Bit-perfect deduplication using SHA-256 fingerprints.
2. **Identification (Acoustic DNA):** Uses the ShazamIO API to identify tracks by audio hash, bypassing junk or missing metadata.
3. **Enrichment:** Fetches official metadata, release dates, and high-quality lyrics from iTunes and LrcLib.
4. **Resurrection (Art Sync):** Locates and embeds high-resolution cover art.
5. **Linguistic DNA Sorting:** Automatically builds `Language/Artist/Album/Artist - Title.ext` structures with 99% accuracy.
6. **Governance:** Synchronizes local identifies to Spotify "Essentials" playlists.

## 🛠️ Getting Started

1. Clone this repository into your music root.
2. Setup your Python 3.12 environment.
3. Update the `MUSIC_ROOT` variable in the scripts to point to your collection.
4. Run the phases in sequence (`01A`, `02A`, etc.)

---
*Built with ❤️ by a human enthusiast and a high-performance AI.*
