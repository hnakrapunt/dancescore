# Write a dance

A dance is one YAML file named `*.dance.yaml`. Start from the example in the [README](../README.md).

To see it, open DanceScore and drop the file on the page, or choose it with **Open file**. The compiler checks the dance as it opens:

1. its structure, against the JSON Schema;
2. the choreography: timing, progression, and that fixed sets return home.

An error names the problem and leaves the previous dance on screen. Warnings, such as a call that may overrun, appear above the player. After editing, reload the page.

### Validate while you write

Put this line first in the dance, and an editor that runs `yaml-language-server` gives completion, default values, hover descriptions and validation. VS Code with the YAML extension and Neovim with `yamlls` both do.

```yaml
# yaml-language-server: $schema=../schemas/dance.schema.yaml
```

- The schemas are JSON Schema draft-07, written in YAML.
- `dance.schema.yaml` covers dances that use the built-in figures, and `library.schema.yaml` covers figure libraries.
- The path is from the dance to the schema. Outside a checkout, give the address of the one on the website, at `/schemas/dance.schema.yaml`.
- The schema checks the structure, the parameters, that each figure is danced in the formation, and that there are enough couples.
- Whether the figures follow on from each other depends on where they leave the dancers, which a schema cannot work out. In a checkout, `mise exec -- uv run dancescore check <files or folders>` compiles dances and figure libraries and gives the file and line of what is wrong. It also makes the checks a published dance must pass, and exits with 1 if anything is wrong.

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
| Duple minor, with the ones leading | Contra corners, a long wave down the middle with balances and slides, and a wave of four with turns, a balance and a swing. |
| Triple minor | The ones turn and cast, and lines of three go forward and back across the set and along it. |
| A round for four couples | Siding and arming that change places, a star inside a ring, arches, and lines of four that cross. |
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
- A length can follow the size of the set. `repeats: couples` dances one round for each couple. A figure’s `counts` can be so many for each couple, with a fixed number added or taken away, and a `wait` can last until the round reaches a multiple of some number of counts. A `wait` with nothing left to fill is left out:

  ```yaml
  - reel-the-set:
      counts:
        per-couple: 8
        plus: -4
  - wait:
      counts:
        fill: 16
  ```

  Leave out the `counts` of a section whose length varies.
- `tempo` is dancing counts per minute. `counts-per-bar` records the mapping to musical bars. A dance has one of each.
- `tune` is the name of a tune in the [library](../dances/tunes), which is its file’s without `.mid`, or the `https` address of a MIDI file anywhere that lets other sites read it. The player plays one beat of the tune to a count, and a listener can mute it. A tune should last a whole number of rounds, or a round a whole number of times through it. The editor says when it does not.
- `lead-in` is how many beats of the tune sound before count one. Leave it out when the file says so itself, with a MIDI marker named “Count one” where the dance begins, as those in the library do.

Defaults:

| Field | Default |
| --- | --- |
| `formation` | `two-couple-proper` |
| `tempo` | 112 |
| `repeats` | 4 |
| `counts-per-bar` | 2 |
| `couples` | 4 in duple-minor sets, circles and `longways-proper`, which take 2 to 16 |

The compiler prepares `repeats` rounds. The timeline always shows one form, and **Loop** decides whether playback continues.

Figure and section lengths are whole counts. A call's `lead` may be timed to a quarter of a count. Movement is smooth between counts, and pausing holds the start of the current count.

### Progression

| Formation | How a round ends |
| --- | --- |
| Duple minor | Couples trade places with their neighbors. An unpaired couple at an end waits out a round and comes back in the other role. In an improper set that couple crosses over during the first eight counts of waiting. |
| `three-couple-proper`, `longways-proper` | The whole set dances together. The top couple finishes at the bottom and every other couple one place up: 2, 3, 1 for three couples. |
| `circle`, `double-circle` | Everyone finishes beside a partner. That is the same one, or a new one after an exchange: `toss` or `turn-under` passes to the next and `chain-and-turn` to the second along. A round can have more than one, and what follows each is danced with the new partner. Numbers and couple colors stay with the original dancers. |
| `couples-facing-couples` | Couples face couples down the room, each woman on her partner’s right. A couple passes on to meet the next, as with `waltz-on`, and at either end turns about and waits a round. |
| `three-couple-set`, `longways-set` | The whole set dances together and everyone finishes where they began. |
| `triple-minor-proper` | The ones dance with the two couples below and go down a place each round. At the foot they dance with one couple. |
| `two-couples-facing`, `round-for-four` | Two couples facing, or four in a ring. Everyone finishes where they began. |
| `threes-facing-threes` | `couples` counts lines of three, a man between two women, each facing another down the room. A line passes through the one it faces, and at either end turns about and waits a round. The middle dancer’s right and left partners are whoever stands on that side as the line faces. |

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
