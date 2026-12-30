# Design

How DanceScore is put together, where its limits are, and how to extend it toward the [Up A Double](https://www.upadouble.info/) collection.

## How it fits together

- **Dances stay concise.** A library definition supplies defaults, parameter schemas, teaching language and prompt templates. The generated JSON Schema and the compiler both read those definitions.
- **One compiled timeline** feeds the player, the GIF and MP4 exports and the preview pictures. Both exports paint the same frames; the MP4 is encoded by the browser's own video encoder, H.264 where it has one and VP9 otherwise, with no audio.
- **The compiler returns data only.** The player is one fixed page, built once, and the app hands it a compiled dance as an object. A dance’s title, notes and source reach the page through text properties, so no page is assembled from a dance’s text.
- **Library dances are published compiled**, so only a visitor’s own YAML needs the compiler in the browser.
- **Rules live in the library.** Which formations a figure belongs to, what it must come after and whether it ends the round are stated in the figure library, not in the compiler. A new figure brings its own rules, and the tests check every figure against them.
- **Movements enforce what the geometry supports**, even for definitions in a custom library.

JSON Schema plus a semantic compiler is enough for the first vocabulary. A general choreography solver or a second schema language would add complexity before the corpus shows a need.

## Current boundary

The player supports proper and improper two-couple sets, progressive duple-minor sets in either arrangement, proper three-couple sets, proper longways sets of any length danced as one, lines of three facing lines of three, single circles and two types of circle mixers. Arbitrary participant selectors and concurrent sequences remain future work.

How each kind of set must end a round:

- Fixed sets return to place.
- Duple-minor couples trade rows and keep sides.
- Three-couple and whole longways sets send the top couple to the bottom: 2, 3, 1.
- Mixers check the next partner’s physical place, after allowing for a common rotation around the circle.

Other progression patterns need their own checks.

### The timeline

- Positions are sampled at eight frames per count and interpolated by the player.
- The compiled motion runs at a steady pace and turns corners in an instant. The player averages each pose over a third of a count either side, which eases every start, stop and change of direction.
- Movements compute their positions analytically, including exact endpoints.
- Heading follows the figure, with a short transition into its facing.
- Hand links illustrate the connection. They do not constrain arm length or model limbs.
- Setting is a small side-to-side displacement, not detailed footwork.
- The player speaks no calls. Its sounds are a metronome tick and the notes of the dance's tune, a MIDI file, both scheduled on the audio clock a little ahead so they land on the count.
- A MIDI file plays one beat to a count, at the dance's pace and not its own. The beat is the note of the signature the file spends longest in, dotted in jig time; in two or four it is twice that note when the file's tempo puts that nearer the dance's. Beat zero is the first whole bar, so an upbeat sounds in the lead-in. A marker named “Count one” in the file, or the dance's `lead-in`, puts more beats before count one, and the lead-in grows to hold them. Notes past the end of the dance are not played. A shorter tune goes round again from the beat on count one, in whole bars and without its upbeat. Percussion is left out. A channel's volume setting scales its notes.

### Room for the dancers

The player always draws dancers at twice life size: 72 units across the shoulders, 22 behind the center and 38 in front to the tip of the head, inside an outline 3.4 wide. Every movement’s path keeps dancers that size apart. The distances are named as `constants` in `src/dancescore/data/movements.yaml`, and `src/dancescore/checks.py` fails a dance in which any two outlines overlap.

| Situation | Spacing |
| --- | --- |
| Turns | Close to 80 apart. Corners close to half their distance. |
| Hooked elbows and swings | Partners side by side, 76 apart, facing the way they walk. |
| Passing | Lanes 80 wide. |
| A couple leading through | The standing couples step back 40. |
| Whole-set reel | The lines stand back 46, so elbow turns fit in the middle and at both sides at once. |
| Marching down the outside | A lane 184 out, clear of the arch at the foot. |
| Two neighboring couples waiting out an improper round | Each eases 24 away as they cross over. |
| Line of four | 78 apart, walking 40 below the twos’ places. Its ends then turn in 38 below that, clear of the middles backing up and of a couple waiting a place below. |
| Ladies chain | The men step back 14 as the woman beside them sets off. |

### Conventions of movement

- **Casts** start the long way round. A dancer facing their partner turns away from where they are going, up and out to cast down, stepping about 12 that way as they turn, and never turns across the set. A dancer who already faces out just goes.
- **A couple who reach an end of a proper set facing out of it**, as the twos do after leading up from the arch, turn toward each other to face back in while they wait.
- **`with`** says who dances a figure together: partners, the two neighbors on each side of a hands four, or its two men or women.
- **A swing** is a clockwise turn side by side, with as many turns as fit four counts each. On the side of the set it adds a half turn when needed, so that it finishes facing across with the lady on the right.
- **A ladies chain:** the women change places by the right shoulder and each turns left to face back across, while the men turn once round to the left.
- **Corners who cross** pass by the right shoulder and then turn right, toward each other, to face back across.

## Grow from verified dances

Use a small representative set of real dances to drive each extension. For each dance:

1. Record its stable Up A Double dance-page URL, author, interpreter, and applicable license in `source`. Different interpretations are distinct records.
2. Preserve the interpretation decisions needed for executable movement. A label such as “hey” is insufficient evidence of hands, shoulder, path, or ending facing.
3. Write concise YAML using existing figures, adding reusable aliases or sequences before adding movement code.
4. When a missing figure needs a new capability, add the smallest shared primitive or participant/relationship selector justified by that figure and another representative use. Keep native geometry independent of figure wording.
5. Verify endpoints, timing, facing, partners, and progression against the source animation/instructions. Review the spoken prompts independently with a caller.
6. Count a dance as converted only after the compiled dance passes those checks. A source record, a YAML skeleton, or a low-level path transcription is not a verified concise conversion.

Further additions should follow actual corpus frequency. Likely needs include more heys and figures for squares. Collect the site’s figure and formation metadata before prioritizing them.

## Import and coverage

Up A Double already publishes [its XML documentation and compiler](https://upadouble.info/dancexml/).

- **Source data.** Its XML describes paths and display and audio calls. Recovering semantic figure boundaries from paths may need interpretation. Reuse available source data; do not infer exact choreography from rendered video.
- **Availability.** Before a bulk migration, establish which original dance XML files are available. The compiler download and the figure and template archives do not establish that the whole per-dance corpus is downloadable.
- **Rights.** Individual pages carry differing rights information, so preserve dance-specific attribution and licensing.
- **Inventory.** A future import tool should keep an inventory keyed by the site’s dance ID and report `unconverted`, `needs-figure`, `needs-interpretation` and `verified` states, with links to the concise file and unresolved requirements. Never report a source-preserving fallback as a verified concise dance.
- **Snapshots.** A content-addressed source snapshot can support reproducible comparisons once actual corpus inputs justify it. None is needed yet.
- **Crawling.** The site requests a 20-second crawl delay in `robots.txt`. A future crawler must honor that and cache results. This version does not crawl or bulk-convert the collection, download recordings, or bundle the site’s material.

## Possible future interfaces

Add capabilities when representative dances require them, preserving the current shorthand:

- Parameterized participant and relationship selectors, with identity versus current-position semantics explicit.
- Concurrent branches with disjoint participant ownership and equal-duration checks.
- Reusable multi-part choreography, phrase-local meter changes, and formation-specific progression assertions.
- Figure implementations backed by paths when analytic primitives are unsuitable; subsequent extraction of reusable figures where possible.
- A native XML adapter if the existing renderer provides useful capabilities beyond the independent player. Do not maintain an adapter merely to reproduce outputs already covered.
- Measured speech durations and recorded prompts, retaining explicit cue windows and warning on overruns.

Libraries are local declarative YAML today. An executable plugin interface is unnecessary until there are independently developed movement providers with a concrete distribution need.
