# Extending toward the Up A Double collection

The immediate implementation keeps the dance documents concise and owns shared behavior in one place: a library definition supplies defaults, parameter schemas, teaching language, and prompt templates. The generated JSON Schema and the compiler both consume those definitions. A single compiled timeline feeds the player.

The compiler returns data only. The player is one fixed page, built once, and the app hands it a compiled dance as an object. A dance's title, notes and source reach the page through text properties, so no page is assembled from a dance's text. The website publishes each library dance's compiled data, so only a visitor's own YAML needs the compiler in the browser.

A general choreography solver or a second custom schema language would add complexity before the corpus demonstrates a need. JSON Schema plus a semantic compiler is sufficient for the first vocabulary. Native movement contracts enforce what the geometry actually supports, even for custom library definitions. Which formations a figure belongs to, what it must come after and whether it ends the round are stated in the figure library, not in the compiler, so a new figure brings its own rules and the tests check every figure against them.

## Current boundary

The player supports proper and improper two-couple sets, progressive duple-minor sets in either arrangement, proper three-couple sets, proper longways sets of any length danced as one, single circles and two types of circle mixers. Arbitrary participant selectors and concurrent sequences remain future work.

Fixed sets return to place. Duple-minor couples trade rows and keep sides. Three-couple and whole longways sets send the top couple to the bottom: 2, 3, 1. Mixers check the next partner’s physical place after allowing for a common rotation around the circle. Other progression patterns need their own checks.

The positional timeline is sampled at eight frames per count and interpolated by players. The compiled motion runs at a steady pace and turns corners in an instant, so the player averages each pose over a third of a count either side to ease every start, stop and change of direction. Library primitives compute their positions analytically, including exact intended endpoints. Heading follows the relevant figure with a short transition into its facing. Hand links illustrate the connection; they do not constrain arm length or model limbs. Setting is represented by a small side-to-side displacement, not detailed footwork. The player is silent; audio is not part of the first implementation.

The player always draws dancers at twice life size: 72 units across the shoulders, 22 behind the center and 38 in front to the tip of the head, inside an outline 3.4 wide. Every primitive's path keeps dancers that size apart, which is why turns close to 80 units (corners to half their distance), hooked elbows bring partners side by side 76 apart, facing the way they walk, passing lanes are 80 wide and standing couples step back 40 for a couple leading through. In a whole-set reel the lines stand back 46 so elbow turns fit in the middle and at both sides at once, and a line marching down the outside keeps to a lane 184 out, clear of the arch at the foot. Two neighboring couples waiting out an improper round each ease 24 away as they cross over. A cast starts the long way round: a dancer facing their partner turns away from where they are going, up and out to cast down, stepping about 12 that way as they turn, and never turns across the set. A dancer who already faces out just goes. A line of four stands 78 apart and walks 40 below the twos’ places; its ends then turn in 38 below that, which clears both the middles backing up and a couple waiting a place below. A couple who reach an end of a proper set facing out of it, as the twos do after leading up from the arch, turn toward each other to face back in while they wait. A figure’s `with` parameter says who dances it together: partners, the two neighbors on each side of a hands four, or its two men or women. A swing is a clockwise turn side by side, 76 apart like hooked elbows, with as many turns as fit four counts each; on the side of the set it adds a half turn when needed so that it finishes facing across with the lady on the right. In a ladies chain the women change places by the right shoulder and each turns left to face back across, while the men step back 14 as the woman beside them sets off and turn once round to the left. Corners who cross pass by the right shoulder and then turn right, toward each other, to face back across. `patterns.py` names these distances, and a test fails when any two outlines in a test dance overlap at full size.

## Grow from verified dances

Use a small representative set of real dances to drive each extension. For each dance:

1. Record its stable Up A Double dance-page URL, author, interpreter, and applicable license in `source`. Different interpretations are distinct records.
2. Preserve the interpretation decisions needed for executable movement. A label such as “hey” is insufficient evidence of hands, shoulder, path, or ending facing.
3. Write concise YAML using existing figures, adding reusable aliases or sequences before adding movement code.
4. When a missing figure needs a new capability, add the smallest shared primitive or participant/relationship selector justified by that figure and another representative use. Keep native geometry independent of figure wording.
5. Verify endpoints, timing, facing, partners, and progression against the source animation/instructions. Review the spoken prompts independently with a caller.
6. Count a dance as converted only after the compiled dance passes those checks. A source record, a YAML skeleton, or a low-level path transcription is not a verified concise conversion.

Further additions should follow actual corpus frequency. Likely needs include siding, arming, partner and neighbor swings, and additional heys. Collect the site’s figure and formation metadata before prioritizing them.

## Import and coverage

Up A Double already publishes [its XML documentation and compiler](https://upadouble.info/dancexml/). Its XML describes paths and display/audio calls; recovering semantic figure boundaries from paths may require interpretation. Reuse available source data rather than attempting to infer exact choreography from rendered video.

Before a bulk migration, establish which original dance XML files are available. The compiler download and figure/template archives do not establish that the whole per-dance source corpus is downloadable. Individual pages also carry differing rights information, so preserve dance-specific attribution and licensing.

A future import tool should maintain an inventory keyed by the site’s dance ID and report `unconverted`, `needs-figure`, `needs-interpretation`, and `verified` states, with native links to the concise file and unresolved requirements. Never report a source-preserving fallback as a verified concise dance. A content-addressed source snapshot can support reproducible comparisons once actual corpus inputs justify it; none is needed for the original practice examples.

The site requests a 20-second crawl delay in `robots.txt`. A future crawler must honor that and cache results. This first version does not crawl or bulk-convert the collection, download recordings, or bundle the site’s material.

## Possible future interfaces

Add capabilities when representative dances require them, preserving the current shorthand:

- Parameterized participant and relationship selectors, with identity versus current-position semantics explicit.
- Concurrent branches with disjoint participant ownership and equal-duration checks.
- Reusable multi-part choreography, phrase-local meter changes, and formation-specific progression assertions.
- Figure implementations backed by paths when analytic primitives are unsuitable; subsequent extraction of reusable figures where possible.
- A native XML adapter if the existing renderer provides useful capabilities beyond the independent player. Do not maintain an adapter merely to reproduce outputs already covered.
- Measured speech durations and recorded prompts, retaining explicit cue windows and warning on overruns.

Libraries are local declarative YAML today. An executable plugin interface is unnecessary until there are independently developed movement providers with a concrete distribution need.
