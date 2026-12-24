<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/banner-movil.svg">
    <img src="assets/banner.svg" alt="PLAYLIST — made-to-order playlist generator, by 3spC0d3x" width="100%">
  </picture>
</p>

<p align="center">
  <img alt="author" src="https://img.shields.io/badge/BY-3spC0d3x-ffffff?style=for-the-badge&labelColor=000000">
  <img alt="version" src="https://img.shields.io/badge/VERSION-1.0.1-2b2b2b?style=for-the-badge&labelColor=000000">
  <img alt="python" src="https://img.shields.io/badge/PYTHON-3.10%2B%20%C2%B7%20STDLIB-2b2b2b?style=for-the-badge&labelColor=000000">
  <a href="https://github.com/3spC0d3x/GhostPlaylist/actions/workflows/ci.yml"><img alt="tests" src="https://img.shields.io/github/actions/workflow/status/3spC0d3x/GhostPlaylist/ci.yml?branch=main&label=TESTS&style=for-the-badge&labelColor=000000&color=2b2b2b"></a>
  <a href="https://github.com/3spC0d3x/GhostPlaylist/actions/workflows/codeql.yml"><img alt="codeql" src="https://img.shields.io/github/actions/workflow/status/3spC0d3x/GhostPlaylist/codeql.yml?branch=main&label=CODEQL&style=for-the-badge&labelColor=000000&color=2b2b2b"></a>
  <img alt="license" src="https://img.shields.io/badge/LICENSE-ALL%20RIGHTS%20RESERVED-2b2b2b?style=for-the-badge&labelColor=000000">
</p>

<p align="center"><b>English</b> · <a href="README.es.md">Español</a></p>

Playlist generator for client orders: you give it **1 to 5 example songs**, say **what it's for**
("speaker in a tapas bar, calm in the afternoon") and **how many songs or minutes** you want, and the
app builds a list of related songs, tuned to that use and ordered so it flows.

It runs locally, with no accounts and for free. No dependencies: just Python 3.10+.

<p align="center">
  <img src="assets/captura.png" alt="GHOST//PLAYLIST generating a list for a café" width="900"><br>
  <sub><code>SCREENSHOT WITH MADE-UP ARTISTS AND SONGS (test data)</code></sub>
</p>

<p align="center">
  <img src="assets/demo.gif" alt="Animated demo" width="820"><br>
  <sub><code>DEMO · MADE-UP DATA</code></sub>
</p>

> The interface and the order text are in Spanish.

## How it picks the songs

Spotify no longer lets new apps use its recommendations (since November 2024),
so the app does the same with open sources:

1. **Finds your seeds** on Deezer (text `Artist - Song`, or a Spotify or Deezer link).
2. **Gathers candidates** from several sources for each seed:
   Deezer's *artist radio* (a mix of similar artists), the hits of *related artists*,
   other songs by the same artist and, if you add a free key, *similar tracks from Last.fm*
   (what the same people listen to, the closest thing to Spotify's "recommended").
3. **Scores** them: more points when several different seeds point to the same song or artist.
4. **Fits the use** with a profile: tempo (BPM), popularity, era and explicit lyrics.
5. **Picks with variety** (max songs per artist) and **orders** by flow:
   flat (background), wave (up and down), rising (gym, party) or falling. Never two
   in a row by the same artist.

Built-in profiles: general, bar, restaurant, café, shop, hair salon, gym, party, wedding,
birthday, relax/spa, work, terrace, car. The order text tunes them (in Spanish): *tranquilo* (calm),
*animado* (lively), *sin tacos* (no swearing), *conocidas* (well-known), *descubrir* (discover),
*años 80* (80s), *actuales* (current), *2 horas*, *40 canciones*, *que vaya subiendo* (build up)...

## How to use it

**App:** double-click `PLAYLIST.cmd` (opens the browser at `127.0.0.1:8660`).
You can play 30 s of each song, swap one for a similar one, remove, reorder, generate
another version, copy the list and save it as TXT, CSV (Excel), M3U, JSON and an
**HTML sheet** to send to the client.

**Command line:**

```bat
python playlist.py crear -s "Queen - Don't Stop Me Now" -s "ABBA - Dancing Queen" ^
    -u "bar de tapas, animado, canciones conocidas" -n 40 --cliente "Bar Paco"
python playlist.py crear --semillas-archivo semillas.txt -u "cena tranquila" --minutos 120 --json
python playlist.py entender "boda en la playa, años 80, 3 horas"
python playlist.py perfiles
```

Playlists are saved in `playlists/` and the history in `datos/historial/`.

### Moving it to Spotify

Copy the list (**COPIAR LISTA** button or the `.txt`) and paste it into a free importer
such as TuneMyMusic or Soundiiz. Direct export to Spotify needs your own Spotify developer
app; it's left as a future improvement.

### Last.fm (optional)

Create a free key at <https://www.last.fm/api/account/create> and paste it in
**AJUSTES** (settings) (or `python playlist.py lastfm YOUR_KEY`). It is saved in `config.local.json`,
which is never pushed to GitHub.

## Tests

`PRUEBAS.cmd` or `python -m unittest discover -s tests -t .` (uses a fake Deezer, no Internet needed).
They run automatically on **GitHub Actions** (Windows and Linux, Python 3.10 and 3.13) on every change; the
**TESTS** badge above shows the result. **CodeQL** scans the code. Version history in [CHANGELOG.md](CHANGELOG.md).

## Third-party data

Metadata, covers and 30 s previews: [Deezer API](https://developers.deezer.com/).
Optional similarity: [Last.fm API](https://www.last.fm/api). The app respects their rate
limits and keeps a local cache to avoid repeating requests.

## License

All rights reserved. See [LICENSE](LICENSE).
