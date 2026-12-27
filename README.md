# DanceScore

[Open DanceScore](https://hnakrapunt.github.io/dancescore/) · [Try Orchard Lane](https://hnakrapunt.github.io/dancescore/orchard-lane?count=34&focus=1) · [Save offline](https://hnakrapunt.github.io/dancescore/DanceScore.html)

Write country dances as figure identifiers in YAML and compile them into animated diagrams and caller instructions. Figure libraries own the defaults, movement semantics, teaching text, and short prompts. JSON Schema supplies editor completion and structural validation. The compiler checks choreography and timing.

The figure library supports two-couple sets, progressive duple-minor longways sets, three-couple sets, circles and partner-changing mixers. The examples include historical interpretations and original practice dances.

```yaml
format: dancescore/0.1
title: Back Where We Started
formation: two-couple-proper
sequence:
  - circle-left
  - circle-right
  - partner-back-to-back
  - partner-two-hand-turn
```

## Browse and share dances

Search the [dance library](https://hnakrapunt.github.io/dancescore/) by title, alternate name, tune, formation or number of couples. Try “Gay Gordons” for La Chapelloise. Select a title to play it, or use the download arrows for its YAML and any figure library. During playback, the book reopens the library and the folder opens a local file. The hosted player compiles in your browser and keeps local YAML on your device.

Each hosted library dance has a shareable page such as [Orchard Lane](https://hnakrapunt.github.io/dancescore/orchard-lane). GitHub Pages accepts the address with or without `.html`. Both forms include the title and diagram for link previews. Older `?score=orchard-lane` links still open the dance, but preview services see only the library title. Share the address from the player or copy the title link in the library. The offline file keeps using `?score=`.

To play a dance from another server, paste a public HTTPS link to the raw YAML into **Open URL**. The server must allow cross-origin reads (CORS). A `.dance.yaml` file can refer to up to eight sibling YAML libraries by simple filename. The player puts the source link in `?url=`, so avoid secrets or private access tokens.

Pause before copying the address. The counter starts at 1 each round. The URL stores whole counts elapsed since the first movement, so `count=0` shows the first count and `count=34` shows the third count of Orchard Lane’s second round. Negative counts cover the lead-in. Older fractional or `tick=` links open at the start of the corresponding whole count. The address also records speed, play state, looping, paths, focus and source notes. The color theme follows the system by default. Light and dark overrides stay in your browser, and shared links leave the recipient’s theme alone.

## Open a dance offline

Double-click `DanceScore.html` in a modern browser. Choose a YAML file or drop it on the page. Select sibling figure libraries alongside the dance. Everything runs locally, including the compiler. The loading screen previews a one-line YAML title when available, falling back to the filename. Playback waits for the floor to appear.

Bookmark the resulting address, for example `DanceScore.html?dance=practice.dance.yaml&count=6&speed=0.75&play=0&paths=1&notes=0`. The filename refers to the most recent successful selection with that name in this browser profile for this copy of the app. The browser stores the selected YAML and libraries locally.

Hover over the folder in the header to see the filename. Reloading reads the original files when the browser allows it. A gold dot on the folder marks a **Saved copy**. Use **Read original** to renew access where supported, or **Open YAML** to select the files again. On another device or after clearing browser storage, the link prompts for the files.

To build the reusable app from this checkout, run `uv run --locked python tools/build_app.py`. The first build uses curl to download a pinned Pyodide runtime and its Python packages. It checks their hashes and caches them under `build/browser`. Copy `build/DanceScore.html` anywhere. The static website goes in `build/site`.

To publish a new dance, add a `*.dance.yaml` file and any sibling figure libraries to `examples/`. Each push to `main` validates the dances, builds the [server listing](https://hnakrapunt.github.io/dancescore/dances/index.json) and offline library, runs tests, and deploys to GitHub Pages. Use stable filenames to keep shared links working. The Pages workflow sets `DANCESCORE_SITE_URL` to the public site root so the build can render preview images with Chrome or Playwright Chromium and include their absolute URLs.

## Playback

For longways sets, the player puts the band on the left when that makes the dancers larger. Otherwise the band stays at the top. The arrow marks the direction of “up” in both layouts.

The floor fits the available space automatically. Zoom and pan are disabled. Older links containing those settings still open at their count with the full floor visible.

On longways sets of four or more couples, the four dots inside corners toggle **Focus on first set** (`focus=1`). This shows the first complete minor set nearest the band, plus the couple waiting out at that end when present. The visible dancers change as couples progress. Switch back to the full set at any time.

The large timer follows the shape of the set. Bold marks show whole counts. Fine marks show subdivisions when space allows. **Start speaking when the sweep reaches the gold dot.** The dot fills and the prompt grows. The countdown inside Play/Pause turns amber at two, coral at one and green on **GO**. The button remains available throughout the countdown. The call then slides into the current move’s place. On a phone, the moves appear below the floor, stacked in portrait and side by side in landscape. Reduced motion skips the transition, disables trails and advances the indicators in steps.

The center button plays or pauses. Back jumps to the previous figure during the first two counts, then restarts the current figure. For figures shorter than four counts, the cutoff is halfway through. Next jumps to the next figure. Swipe up over the moves for Next, swipe down for Back, or tap the upcoming call to jump to it. The curved arrow restarts with the lead-in, the three dots open display and export options, and the speed multiplier opens the speed menu. The folder opens another file. Dances with source information have an info button in the header.

The two circling arrows toggle looping. The lead-in runs once when the dance starts. With `loop=1`, the player continues into the next form without another lead-in, preserving progression through the compiled rounds. Turn looping off to finish the current form and stop on its final count. Looping defaults to off, so normal playback finishes after one form.

The timeline shows one form. Dividers mark sections and each segment spans one figure in proportion to its duration. The playhead returns to the beginning for the next round. Hover over the track or drag to see the move and its count length. Wider screens also show the preceding and following moves in the preview. The focused timeline moves one count at a time with the arrow keys. Outlined paths shorten behind each dancer as the move proceeds.

## Colors and GIF export

The three-dot menu offers colors by original couple, men/women, or position within the set. Position colors change when a couple takes a new role in the next form. Couples waiting out are gray. The choice is included in shared links as `colors=role` or `colors=position`. A YAML file can set its default with `appearance: {color-by: position}`. Colors are visual aids and do not alter partners or choreography.

Choose **Save one form as GIF**, then **Download GIF**. Export uses the current form, theme, color mode and focused-set view at the dance’s normal tempo, without a lead-in or controls. A GIF loops its one form, so progressive dances return to that form’s initial arrangement when the image repeats. Export can be canceled and restores playback when finished. Everything runs locally, including for uploaded files.

The CLI also supports `dancescore compile dance.yaml --gif`. Install `dancescore[gif]` and run `playwright install chromium` once. `--fps` controls frame rate up to 30 fps for GIFs. The browser export uses 20 fps and a maximum dimension of 640 pixels. Both exports use the browser player’s drawing code and the bundled MIT-licensed [gifenc 1.0.3](https://github.com/mattdesl/gifenc) encoder.

## Example dances

| File in `examples/` | What to try |
| --- | --- |
| [practice.dance.yaml](examples/practice.dance.yaml) | Two couples returning to place |
| [a-change-of-neighbors.dance.yaml](examples/a-change-of-neighbors.dance.yaml) | A Change of Neighbors, four couples progressing in a proper set |
| [orchard-lane.dance.yaml](examples/orchard-lane.dance.yaml) | Six couples in an improper longways set |
| [lantern-ring.dance.yaml](examples/lantern-ring.dance.yaml) | Six couples in one circle with partner turns |
| [hole-in-the-wall.dance.yaml](examples/hole-in-the-wall.dance.yaml) | Casts, corner crossings, and progression in 48 counts |
| [yellow-stockings.dance.yaml](examples/yellow-stockings.dance.yaml) | Double corner turns, slipping down the middle and four changes |
| [toss-the-duchess.dance.yaml](examples/toss-the-duchess.dance.yaml) | The progressive [Official Bransle](https://www.pbm.com/~lindahl/dance/Official_Bransle.html) with one exchange per round |
| [march-of-the-three-kings.dance.yaml](examples/march-of-the-three-kings.dance.yaml) | [Old Dominion’s version](http://dominiondance.com/dance-terms-and-tips/carolans-welcome/) to O’Carolan’s Welcome, with estimated rehearsal counts |
| [comical-fellow.dance.yaml](examples/comical-fellow.dance.yaml) | The 40-bar dance with four claps and a half turn in each B section |
| [physical-snob.dance.yaml](examples/physical-snob.dance.yaml) | Three couples take turns leading the set through poussettes and casts |
| [la-chapelloise.dance.yaml](examples/la-chapelloise.dance.yaml) | [Progressive Gay Gordons](https://www.barndances.org.uk/detail.php?Title=English_Gay_Gordons) with balances and partner changes |

The Hole in the Wall follows [The Dancing Master, 1698](https://playforddances.com/dances/hole-in-the-wall/) and [Up A Double](https://www.upadouble.info/dance.php?id=HoleInTheWall). This interpretation uses right-shoulder crossings.

## Watch a dance while editing

Requires Python 3.11+. With [uv](https://docs.astral.sh/uv/):

```sh
uv tool install --editable '.[video]'
dancescore init ~/Documents/Dances
cd ~/Documents/Dances
dancescore check practice.dance.yaml
dancescore play practice.dance.yaml
```

The player opens in your browser. Press Play to start. Saving the dance or a referenced library reloads the preview at the beginning. If an edit fails validation, the last valid dance stays available alongside the error. Ctrl-C in the terminal stops the local server. Use `--no-browser` to print the URL without launching a browser.

Run `dancescore play` without a filename for a file picker. You can also drag a dance onto the player. Files selected in the browser are snapshots. To use sibling libraries, select them alongside the dance. For nested paths or live editing, launch the file from the command line. Playback runs locally in memory and writes no artifacts.

Use `dancescore compile` for standalone files you can share. The `video` extra installs Pillow. Omit it if you do not need MP4. MP4 additionally requires `ffmpeg` on PATH.

From this checkout, use `mise exec -- uv run dancescore …` (or `uv run dancescore …` if uv is already available). `mise.toml` pins the local development tools; `uv.lock` pins dependencies.

```sh
dancescore compile examples/a-change-of-neighbors.dance.yaml -o build/progression
dancescore compile examples/practice.dance.yaml -o build/practice --mp4
dancescore figures
```

A build writes:

| File | Purpose |
| --- | --- |
| `index.html` | Self-contained, offline animation with play/pause, speed, scrubbing, figure navigation, and caller prompts |
| `diagram.svg` | Standalone animated SVG; plays once and holds its final state |
| `caller.md` | Walkthrough and timed short calls |
| `calls.vtt` | Caller-prompt subtitles, including the lead-in |
| `dance.json` | Resolved figures, dancers, sampled positions, hand links, and cue timing |
| `diagram.mp4` | Optional silent video, with prompts and the same lead-in |

Open `index.html` directly in a browser. The player follows the system color scheme by default. Choose Light or Dark in the header to override it. Matching colors and numbers identify original couples. Rectangles represent men and ovals represent women. The heads show which way the dancers face. Press Space to play or pause and the left or right arrow to step one count.

MP4 is silent. Spoken audio and music are not generated or downloaded.

## Neovim

Use your existing YAML language server (`yamlls`) and completion client. `dancescore init` writes a local schema and puts its modeline in the example:

```yaml
# yaml-language-server: $schema=./schema.yaml
```

DanceScore writes JSON Schema draft-07 in YAML by default. This gives figure and parameter completion, default values, hover descriptions, and validation in Neovim. An explicit `.json` output path still produces JSON.

The optional Neovim module in `editor/nvim` adds asynchronous compiler diagnostics on opening/saving `*.dance.yaml` and `*.dance.yml`, plus:

- `:DanceCheck` — check saved choreography, including progression and section lengths.
- `:DancePlay` — open a live preview of the saved file. Close the terminal split with `:bd!` to stop it.
- `:DanceBuild` — compile into `build/<file stem>/` beside the dance file.
- `:DanceSchema` — generate `dancescore.schema.yaml` beside the current dance, including its declared libraries. Add the reported modeline to use it.

Configure it without replacing your LSP setup:

```lua
vim.opt.runtimepath:append('/path/to/dancescore/editor/nvim')
require('dancescore').setup({
  command = { 'dancescore' },
  schema = '/path/to/dancescore/schemas/dance.schema.yaml',
})
```

The optional `schema` associates the built-in vocabulary with all dance filenames. A per-file modeline takes precedence, so custom library schemas remain possible. The module preserves other YAML schema associations. An already-running Neovim needs to load this setup or restart before new commands become available.

## Figures, defaults, and libraries

A scalar uses library defaults. A single-key mapping supplies overrides:

```yaml
sequence:
  - partner-two-hand-turn:
      turns: 0.5
      counts: 4
  - partner-two-hand-turn:
      turns: 0.5
      counts: 4
```

Both half turns together return the dancers to their original places. Fixed-set dances must return everyone home; progressive dances must actually exchange the two couples’ rows while preserving their current sides. Unsupported arrangements produce errors rather than invented movement.

The built-in vocabulary includes circles, partner back-to-back, two-hand and single-hand partner turns, setting, long lines forward and back, three/four changes, and waiting. Run `dancescore figures` for identifiers and descriptions. The default is a full turn/circle, eight counts for most traveling figures, four for setting/waiting, and four counts per change in the named three/four-change aliases. If you override the number of changes, also set the intended duration.

Load local libraries relative to the dance file:

```yaml
libraries: [./my.figures.yaml]
```

An alias can specialize a figure, and a sequence can package a repeated passage:

```yaml
format: dancescore-library/0.1
id: my-club/1
figures:
  left-first-three-changes:
    extends: three-changes
    defaults: {first-pass: left, hands: none}
    call: 'Left first, {changes} changes'
  circles-both-ways:
    sequence: [circle-left, circle-right]
```

Custom libraries cannot silently replace existing identifiers. Aliases inherit parameter schemas, defaults, instructions, and geometry, while overriding named values. Sequence aliases take no parameters in this version. Instruction and call templates can reference resolved parameters; they are not executable code. Most library changes require only YAML. A genuinely new movement primitive requires extending the Python renderer and its parameter contract.

Generate editor intelligence for custom libraries from the same definitions the compiler loads:

```sh
dancescore schema --for my-dance.dance.yaml -o dancescore.schema.yaml
# Or, before writing a dance:
dancescore schema --library my.figures.yaml -o dancescore.schema.yaml
```

Regenerate after changing a library. There is no separate completion vocabulary to maintain. Library-authoring schema: `schemas/library.schema.yaml`. Examples: `examples/custom.dance.yaml` and `examples/local.figures.yaml`.

## Phrasing, progression, and calls

Use `sections` instead of `sequence` when recording phrasing:

```yaml
sections:
  - label: A1
    counts: 16
    sequence: [circle-left, circle-right]
```

A declared section duration is checked against its expanded figures. Labels need not be A1/A2/B1/B2. `counts-per-bar` records the mapping to musical bars; `tempo` always means dancing counts per minute. This version uses one tempo and one bar mapping per dance, with no music synchronization.

The English country library sets `count-step: 0.25` for figure and section durations, call leads, and minor marks on the timer ring. A library can specify `count-step: 0.5` or `count-step: 1` at its top level to require half or whole counts. The largest declared increment applies across the dance. Movement stays smooth. Pausing holds the start of the current count, and scrubbing, links, and the HTML and MP4 counters use whole counts.

The defaults are `formation: two-couple-proper`, `tempo: 112`, `repeats: 4`, and `counts-per-bar: 2`. The compiler prepares `repeats` rounds for progression and exported notation. The interactive timeline always shows one form and the loop button controls whether playback continues. Duple-minor sets and circles take 2–16 couples and default to four. With `formation: circle`, partners stand side by side facing in. The band is at the top of the diagram.

In `three-couple-proper`, each round ends in order 2, 3, 1. In `circle-mixer` and `double-circle-mixer`, finish each round with one exchange (`toss` or `turn-under`, respectively). Numbers and the default couple colors stay with the original dancers. Each man meets the next woman in sequence, wrapping from the last to the first. The compiled `mixer-pairs` lists dancer indices by round.

Duple-minor end effects are explicit: an unpaired couple waits out a round and reverses progression direction for re-entry. In improper formation, that couple crosses over during the first eight counts waiting out. Movements continue in place through the timeline; progression never resets the picture. Other end-effect conventions require future formation definitions.

```yaml
calling:
  profile: concise      # or teaching, for full explanations
  fade-after: 4         # number of rounds with prompts; 0 disables calls
  lead: 2               # optional fixed lead for all calls, in counts
  speech-rate: 180      # estimated spoken words/minute
```

Omit `calling.lead` for automatic timing. Calls start two counts early by default. Longer prompts get extra time based on tempo and speech rate, aiming to finish half a count before the movement. At the default tempo, “Circle left” gets two counts and “Partner, back to back” gets three. To give a single call four counts, write `- partner-back-to-back: {lead: 4}`. This overrides the dance setting without changing the movement duration.

HTML, SVG, subtitles and MP4 share the same lead-in. `caller.md` and JSON retain negative cue counts relative to the first movement. Overlaps and estimated overruns produce warnings. `--strict` turns warnings into a nonzero exit status.

## Validation and development

```sh
mise exec -- uv sync --extra video
mise exec -- uv run pytest
mise exec -- uv run ruff check src tests
mise exec -- uv run playwright install chromium
uv run --locked python tools/build_app.py
DANCESCORE_BROWSER_TESTS=1 mise exec -- uv run pytest
```

Tests cover schema/CLI agreement, library inheritance and cycles, exact figure endpoints, progression and end effects for two through six couples, call lead-in/fading, output escaping, and headless playback and SVG timing. `tests/nvim_smoke.lua` checks the actual configured Neovim’s completions and compiler diagnostics; its invocation is in the file.

The animation is a schematic floor pattern, not a biomechanical simulation or a proof that every movement is comfortable. Collision clearance, historical interpretation, and real calling suitability need human review. See [DESIGN.md](DESIGN.md) for the path to broader figure and corpus coverage.
