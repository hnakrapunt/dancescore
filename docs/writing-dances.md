# Write a dance

A dance is one YAML file named `*.dance.yaml`. Start from the example in the [README](../README.md).

To see it, open DanceScore and drop the file on the page, or choose it with **Open file**. The compiler checks the dance as it opens:

1. its structure, against the JSON Schema;
2. the choreography: timing, progression, and that fixed sets return home.

An error names the problem and leaves the previous dance on screen. Warnings, such as a call that may overrun, appear above the player. After editing, reload the page.

### Validate while you write

Put this line first in the dance, and an editor that runs `yaml-language-server` gives completion, default values, hover descriptions and validation. VS Code with the YAML extension and Neovim with `yamlls` both do.

```yaml
# yaml-language-server: $schema=https://hnakrapunt.github.io/dancescore/schemas/dance.schema.yaml
```

- The schemas are JSON Schema draft-07, written in YAML.
- `dance.schema.yaml` covers dances that use the built-in figures, and `library.schema.yaml` covers figure libraries.
- In a checkout, a relative path such as `../schemas/dance.schema.yaml` works too, as the library’s dances show.
- The schema checks structure, figure identifiers and parameters. The app checks the choreography itself.

### Figures and overrides

A figure written as a plain name uses the library’s defaults. Written as a mapping, it overrides them:

```yaml
sequence:
  - partner-two-hand-turn:
      turns: 0.5
      counts: 4
  - partner-two-hand-turn:
      turns: 0.5
      counts: 4
```

Both half turns together return the dancers to their places.

- A fixed set must return everyone home.
- A progressive dance must actually exchange the two couples’ rows while keeping their sides.
- An arrangement the library does not support is an error, never invented movement.

Defaults: a full turn or circle, eight counts for most traveling figures, four for setting and waiting, and four counts per change in the named three- and four-change figures. If you override the number of changes, set the duration too.

### The built-in figures

The dance schema lists every identifier with its description, and your editor offers them as completions.

| Where | Figures |
| --- | --- |
| Any set of two couples | Circles, partner back-to-back, two-hand and single-hand partner turns, setting, long lines forward and back, three and four changes, right- and left-hand stars, waiting. |
| Improper duple minor (contras) | Neighbor and partner balances and swings, and the two together under one call. Neighbor do-si-dos and allemandes, the ladies chain, a circle of three quarters. |
| Duple minor | The ones go down the outside and back. A line of four walks down the hall and progresses with the ones arching for the twos. |
| A longways set danced as one | The top couple sashays down the set and back, reels the set, and casts off to an arch at the foot, as in the [Virginia Reel](../dances/virginia-reel.dance.yaml). |

Two conventions worth knowing:

- A swing on the side of the set finishes facing across with the lady on the right.
- In a ladies chain the women pull by the right, and each man wheels the woman who arrives round to the left at his side, both facing the same way, until they face across.

### Sections and length

Use `sections` in place of `sequence` to record phrasing:

```yaml
sections:
  - label: A1
    counts: 16
    sequence:
      - circle-left
      - circle-right
```

- A section’s `counts` is checked against its figures. Labels need not be A1, A2, B1, B2.
- A figure’s `counts`, a section’s `counts` and `repeats` can each be a number or a formula of `couples`. A dance whose length depends on its size then states the size once. The Virginia Reel sets `repeats: couples`, and its reel and march take `8 * couples - 4` and `4 * couples + 8` counts by the library’s defaults. A figure whose formula gives no counts in a set of some size is left out of it. The reel ends each round with a `wait` of `(-76 - 12 * couples) % 16` counts, whatever is left of the 16-count phrase, so every round starts on a phrase.
- `tempo` is dancing counts per minute. `counts-per-bar` records the mapping to musical bars. A dance has one of each.
- `music` gives the dance a tune: `file`, a MIDI file beside the dance, or `url`, the HTTPS address of one. `lead-in` is how many beats of the tune sound before count one. The player plays one beat of the tune to a count, and a listener can mute it. A `file` travels inside the compiled dance. A dance opened on its own in a browser, by link or from a file, plays without it, so give those a `url`.

Defaults:

| Field | Default |
| --- | --- |
| `formation` | `two-couple-proper` |
| `tempo` | 112 |
| `repeats` | 4 |
| `counts-per-bar` | 2 |
| `couples` | 4 in duple-minor sets, circles and `longways-proper`, which take 2 to 16 |

The compiler prepares `repeats` rounds. The timeline always shows one form, and **Loop** decides whether playback continues.

Fractions of a count: the English country library sets `count-step: 0.25` for figure and section lengths and call leads. A library can set `count-step: 0.5` or `1` at its top level to require half or whole counts, and the largest step declared applies across the dance. Movement stays smooth either way. Pausing holds the start of the current count.

### Progression

| Formation | How a round ends |
| --- | --- |
| Duple minor | Couples trade places with their neighbors. An unpaired couple at an end waits out a round and comes back in the other role. In an improper set that couple crosses over during the first eight counts of waiting. |
| `three-couple-proper`, `longways-proper` | The whole set dances together. The top couple finishes at the bottom and every other couple one place up: 2, 3, 1 for three couples. |
| `circle-mixer`, `double-circle-mixer` | Finish each round with one exchange, `toss` or `turn-under`. Each man meets the next woman, wrapping from the last to the first. Numbers and couple colors stay with the original dancers. |
| `circle-mixer-by-two` | Finish each round with `chain-and-turn`. Men and women pass on in opposite ways, so each man meets the second woman along. It needs at least three couples. |
| `couples-facing-couples` | Couples face couples down the room, each woman on her partner’s right. A couple passes on to meet the next, as with `waltz-on`, and at either end turns about and waits a round. |
| `three-couple-set`, `longways-set` | The whole set dances together and everyone finishes where they began. |
| `threes-facing-threes` | `couples` counts lines of three, a man between two women, each facing another down the room. A line passes through the one it faces, and at either end turns about and waits a round. The middle dancer’s right and left partners are whoever stands on that side as the line faces. |
| `circle` | Partners stand side by side facing in. |

In a whole longways set, `reel-the-set` takes four counts a turn and is followed by `sashay-back`.

Movement continues in place through the timeline: progression never resets the picture. Other end-effect conventions need new formation definitions.

### Calls

```yaml
calling:
  profile: concise      # or teaching, for full explanations
  fade-after: 4         # number of rounds with prompts; 0 disables calls
  lead: 2               # optional fixed lead for all calls, in counts
  speech-rate: 180      # estimated spoken words/minute
```

- Omit `calling.lead` for automatic timing. Calls start two counts early, and longer prompts get extra time from the tempo and speech rate, aiming to finish half a count before the movement. At the default tempo, “Circle left” gets two counts and “Partner, back to back” gets three.
- To time one call, write `- partner-back-to-back: {lead: 4}`. This does not change the length of the movement.
- Calls before the first movement play during the lead-in.
- Overlaps and estimated overruns produce warnings above the player.

### Colors

Set `appearance.color-by` to `couple`, `role` or `position`. Position colors follow the dancers’ roles in each form, and couples waiting out are gray.

To add figures, movements or formations of your own, see [Figure libraries](libraries.md).
