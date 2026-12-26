# DanceScore

Write country dances as figure identifiers in YAML; compile them into animated diagrams and caller instructions. Figure libraries own the defaults, movement semantics, teaching text, and short prompts. JSON Schema supplies editor completion and structural validation; the compiler checks choreography and timing.

This first version supports a small English-country vocabulary and two-couple or progressive duple-minor formations. It is a starting point for encoding Up A Double’s collection, not a completed conversion of that collection. The included dances are original practice examples.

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

## Run it

Requires Python 3.11+. With [uv](https://docs.astral.sh/uv/):

```sh
uv tool install --editable '.[video]'
dancescore init ~/Documents/Dances
cd ~/Documents/Dances
dancescore check practice.dance.yaml
dancescore compile practice.dance.yaml
```

The `video` extra installs Pillow. Omit it if you do not need MP4. MP4 additionally requires `ffmpeg` on PATH.

From this checkout, use `mise exec -- uv run dancescore …` (or `uv run dancescore …` if uv is already available). `mise.toml` pins the local development tools; `uv.lock` pins dependencies.

```sh
dancescore compile examples/progression.dance.yaml -o build/progression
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

Open `index.html` directly in a browser; no web server is needed. MP4 is silent. Spoken audio and music are not generated or downloaded.

## Neovim

Use your existing YAML language server (`yamlls`) and completion client. `dancescore init` writes a local schema and puts its modeline in the example:

```yaml
# yaml-language-server: $schema=./schema.json
```

This gives figure identifier completion, parameter completion, default values, hover descriptions, and unknown-field/type errors. The schema uses JSON Schema draft-07 for compatibility with existing YAML tooling; the format needs no newer schema keywords.

The optional Neovim module in `editor/nvim` adds asynchronous compiler diagnostics on opening/saving `*.dance.yaml` and `*.dance.yml`, plus:

- `:DanceCheck` — check saved choreography, including progression and section lengths.
- `:DanceBuild` — compile into `build/<file stem>/` beside the dance file.
- `:DanceSchema` — generate `dancescore.schema.json` beside the current dance, including its declared libraries. Add the reported modeline to use it.

Configure it without replacing your LSP setup:

```lua
vim.opt.runtimepath:append('/path/to/dancescore/editor/nvim')
require('dancescore').setup({
  command = { 'dancescore' },
  schema = '/path/to/dancescore/schemas/dance.schema.json',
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
dancescore schema --for my-dance.dance.yaml -o dancescore.schema.json
# Or, before writing a dance:
dancescore schema --library my.figures.yaml -o dancescore.schema.json
```

Regenerate after changing a library. There is no separate completion vocabulary to maintain. Library-authoring schema: `schemas/library.schema.json`. Examples: `examples/custom.dance.yaml` and `examples/local.figures.yaml`.

## Phrasing, progression, and calls

Use `sections` instead of `sequence` when recording phrasing:

```yaml
sections:
  - label: A1
    counts: 16
    sequence: [circle-left, circle-right]
```

A declared section duration is checked against its expanded figures. Labels need not be A1/A2/B1/B2. Counts support quarter-count subdivisions. `counts-per-bar` records the mapping to musical bars; `tempo` always means dancing counts per minute. This version uses one tempo and one bar mapping per dance, with no music synchronization.

Top-level defaults: `formation: two-couple-proper`, `tempo: 112`, `repeats: 4`, `counts-per-bar: 2`. Fixed formations use two couples; duple-minor formations default to four. Men’s/women’s dance roles and original partner identities persist through progression, independently of current place. The band is at the top of the diagram.

Duple-minor end effects are explicit: an unpaired couple waits out a round and reverses progression direction for re-entry. In improper formation, that couple crosses over during the first eight counts waiting out. Movements continue in place through the timeline; progression never resets the picture. Other end-effect conventions require future formation definitions.

```yaml
calling:
  profile: concise      # or teaching, for full explanations
  fade-after: 4         # number of rounds with prompts; 0 disables calls
  lead: 4               # start speaking this many counts before the movement
  speech-rate: 180      # estimated spoken words/minute
```

The leading cue creates a pre-roll shared by HTML, SVG, subtitles, and MP4. `caller.md` and JSON retain negative cue counts relative to the first movement. Calls are estimated at the selected speech rate; overlaps and overruns produce warnings. `--strict` turns warnings into a nonzero exit status. These estimates do not replace listening to an actual caller. Instructions resolve hands, direction, duration and amount explicitly; concise calls assume that detail was taught.

## Validation and development

```sh
mise exec -- uv sync --extra video
mise exec -- uv run pytest
mise exec -- uv run ruff check src tests
mise exec -- uv run playwright install chromium
DANCESCORE_BROWSER_TESTS=1 mise exec -- uv run pytest
```

Tests cover schema/CLI agreement, library inheritance and cycles, exact figure endpoints, progression and end effects for two through six couples, call lead-in/fading, output escaping, and headless playback and SVG timing. `tests/nvim_smoke.lua` checks the actual configured Neovim’s completions and compiler diagnostics; its invocation is in the file.

The animation is a schematic floor pattern, not a biomechanical simulation or a proof that every movement is comfortable. Collision clearance, historical interpretation, and real calling suitability need human review. See [DESIGN.md](DESIGN.md) for the path to broader figure and corpus coverage.
