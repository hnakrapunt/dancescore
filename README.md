# DanceScore

[Open DanceScore](https://hnakrapunt.github.io/dancescore/) · [Try Hole in the Wall](https://hnakrapunt.github.io/dancescore/hole-in-the-wall?focus=1) · [Offline file](https://hnakrapunt.github.io/dancescore/DanceScore.html)

Write a country dance as a list of figures in YAML and watch it as an animated diagram with caller prompts.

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

- **Figure libraries** own the defaults, movement, teaching text and short prompts, so a dance stays short.
- **JSON Schema** gives your editor completion and structural validation.
- **The compiler** checks the choreography and timing.

It supports two-couple sets, progressive duple-minor longways sets, three-couple sets, whole longways sets, lines of three, circles and partner-changing mixers. The library holds real dances only: historical interpretations, traditional dances and modern contras, each with its source.

## Use it

Open the [dance library](https://hnakrapunt.github.io/dancescore/), search, and pick a dance.

- **Your own dance:** use **Open file**, drop a `.dance.yaml` on the page, or paste a link to a dance spec into the search. Your file is compiled in your browser and stays on your device. A link must be public HTTPS on a server that allows cross-origin reads, and it becomes part of the address, so keep secrets out of it.
- **Edit:** **New dance** starts one, and **Edit a copy** on an open dance starts from that one, which stays as it is. The editor offers only figures that can be danced from where the dancers stand, shows the dance as you change it, and saves it as a file on your device.
- **Share:** copy the address. It carries the speed, looping, paths and focus you chose. While you edit a copy of a dance, the address opens the editor on a fresh copy of the original, without your changes.
- **Save:** a dance saves as a looping GIF or an MP4 video. Either is the same picture, whatever the player is showing: the whole set and the whole dance, with paths, dark, at double speed.
- **Music:** choose a tune from the library in the editor, or paste the address of a MIDI file. A dance with a tune plays it, one beat to a count at the dance's pace. The Mute key, or M, silences it. The tune’s name under the title, the bandstand, or C, plays the dance to another tune without changing the dance, and the page's address then links to it with that tune.
- **Keyboard:** the player and the editor both work from the keyboard. Press `?` for the keys, `/` to choose a dance, `H` for the library page, or `E` on an open dance to edit a copy.
- **Offline:** [`DanceScore.html`](https://hnakrapunt.github.io/dancescore/DanceScore.html) is the whole app in one file. Double-click it.

The library’s dances are in [`dances/`](dances/), one file each. A file’s name is its address in the library.

## Write a dance

A dance is one YAML file named `*.dance.yaml`. Start from the example above, open it in DanceScore, and reload after each edit. An error names the problem.

For completion and validation as you type, put this line first, in any editor that runs `yaml-language-server`:

```yaml
# yaml-language-server: $schema=https://hnakrapunt.github.io/dancescore/schemas/dance.schema.yaml
```

- [Write a dance](docs/writing-dances.md): figures and overrides, sections, progression, calls.
- [Figure libraries](docs/libraries.md): your own figures, movements and formations, and what a compiled dance contains.

## Develop

```sh
mise exec -- uv sync
mise exec -- uv run python tools/build_app.py
DANCESCORE_BROWSER_TESTS=1 mise exec -- uv run pytest
```

To publish a dance, add it to `dances/` and push to `main`. The build checks every dance and deploys to GitHub Pages.

- [Develop](docs/development.md): building, publishing, the checks on published dances, and the tests.
- [Design](DESIGN.md): how it fits together, and the path to broader coverage.

## Limits

The animation is a schematic floor pattern, not a biomechanical simulation or a proof that every movement is comfortable. Collision clearance, historical interpretation and real calling suitability need human review.
