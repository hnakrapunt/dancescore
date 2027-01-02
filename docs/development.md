# Develop

```sh
mise exec -- uv sync
mise exec -- uv run pytest
mise exec -- uv run ruff check .
mise exec -- uv run dancescore check dances docs
mise exec -- tsc --build
mise exec -- uv run playwright install chromium
mise exec -- uv run python tools/build_app.py
DANCESCORE_BROWSER_TESTS=1 mise exec -- uv run pytest
```

`mise.toml` pins the development tools and `uv.lock` pins dependencies.

### Build

`tools/build_app.py` writes `build/DanceScore.html`, which can be copied anywhere, and the static website in `build/site`.

- The first build uses curl to download a pinned Pyodide runtime and its Python packages. It checks their hashes and caches them under `build/browser`.
- To build from another folder of dances, run `tools/build_app.py --dances <folder> --out <folder>`.
- After changing a figure library, run `mise exec -- uv run python tools/write_schemas.py` to regenerate `schemas/`. A test fails while they are out of date.

### Pages

`src/dancescore/templates` holds the app (`app.html`, with its scripts `app.js` and `editor.js`) and the player (`player.html`). A line `/* include player/reel.js */` puts that file in its place when the page is built. The player’s parts, in `templates/player`, make one script: they share their names and run in the order `player.html` lists them, so a part can use at once only what comes before it.

`tsc --build` checks the types in both pages’ scripts as they are written, and compiles nothing. What it cannot work out for itself is declared in `types.d.ts`, and in `app.d.ts` for the app alone. The tests run it too.

## Publish

To publish a new dance, add a `*.dance.yaml` file and any sibling figure libraries to `dances/`.

To add a tune to the library, put its MIDI file in `dances/tunes` and run `node tools/mark_tune.mjs <file.mid> "<title>" <beats before count one> <tempo of its dance>`, which writes the title and where count one falls into the file. The build lists every MIDI file in the folder with its length and meter, which it measures with Node, and fails for one without a title or count one. To remove a tune, delete its file.

A tune written with a pick-up also has it at the end, in the last beat or so before the tune comes round to count one, with a MIDI marker named “Pick-up” where it begins. The player plays it only when the tune goes round again. The lead-in holds whatever is to sound the first time.

The library’s reels, hornpipes among them, are played with a slight lilt: eighth notes off the beat fall 55% of the way through it, and the melody’s notes on beats 2 and 4 of the bar are 10 louder in velocity than the rest. Marches are played straight.

Each push to `main`:

1. compiles and checks the dances;
2. builds the listing, `dances/index.json`, each dance’s compiled data under `compiled/`, its frames packed as changes from one to the next, the player page and the offline file;
3. checks the example dance in `docs`, and runs the tests;
4. deploys to GitHub Pages.

The site’s address is only in the repository’s Pages settings. The workflow reads it from there and builds with `--address`, which renders the pictures that links show, with Chrome or Playwright Chromium, and includes their absolute URLs. After changing the custom domain, run the workflow again.

**Stale pages.** GitHub Pages lets browsers reuse a page for ten minutes, and a phone that restores a tab can show an older one for much longer. Each build therefore publishes its id in `build.txt`. An open page compares that with its own id when it loads and whenever its tab comes back into view, and reloads once if the site has moved on. A page showing a file from your device is left alone, because reloading it could ask for file permission again.

### Checks on published dances

A dance that compiles can still be wrong, so the build also checks every dance in `dances/`:

- No two dancers overlap at the size the player draws them. This is checked at the dance’s own size and, where the formation takes any number of couples, with 2, 3, 6 and 16.
- No couple waiting out a round is left facing out of the set.

A dance that fails stops the build, with the dancers and the count named. The checks are in [`src/dancescore/checks.py`](../src/dancescore/checks.py).

### Tests

- **Their own dances.** The tests use dances in `tests/dances`, each made up to show one thing and named for it. The browser tests build their own app from them. They never read `dances/`, so the library can change without touching a test.
- **Driven by the library.** The tests ask the library what each figure allows: every figure is danced in each formation it lists, at several set sizes, and is refused everywhere else. Each test dance is also danced at other set sizes.
- **Also covered:** schema and compiler agreement, library inheritance and cycles, exact figure endpoints, progression and end effects for two through six couples, call lead-in and fading, output escaping, and headless playback. The browser tests drive the offline app and the website once they are built.
- **Speed.** The tests run on every core at once, about 35 seconds for the whole suite with the browser tests on a 14-core laptop. Add `-n 0` to run them one at a time, which is easier to follow when debugging a single test.
