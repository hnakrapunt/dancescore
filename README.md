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

## Contents

- [The library](#the-library)
- [The player](#the-player)
- [GIF export](#gif-export)
- [The offline file](#the-offline-file)
- [The dances](#the-dances)
- [Write a dance](#write-a-dance)
- [Figure libraries](#figure-libraries)
- [Movements](#movements)
- [Formations](#formations)
- [Compiled dances](#compiled-dances)
- [Develop](#develop)
- [Limits](#limits)

## The library

The [dance library](https://hnakrapunt.github.io/dancescore/) is a page of its own, so it can be linked and bookmarked.

- **Search** by title, alternate name, tune, formation or number of couples. Try “La Chapelloise” for Gay Gordons.
- **Dances are listed by the shape of the set.** Where two fit side by side, each is a card with a still of its defining moment. On a narrower screen each is a row with a small plan of how the set starts, squares for men and dots for women.
- **Select a title** to play it. The download arrow gives its YAML, and “Figures” a figure library it brings along.
- **Library dances open at once**, because they are published already compiled.

### Open your own dance

Use the row at the top of the library.

- **Open file** takes a `.dance.yaml` from your device. You can also drop it on the page. Select any sibling figure libraries together with it.
- **Open URL** takes a public HTTPS link to raw YAML on another server. The server must allow cross-origin reads (CORS). The link goes in the address as `?url=`, so avoid secrets or private access tokens.
- A dance can refer to up to eight sibling YAML libraries by simple filename.

Your own YAML is compiled in your browser and stays on your device. The compiler is fetched the first time you open one.

### Share a dance

Each library dance has its own page, such as [Hole in the Wall](https://hnakrapunt.github.io/dancescore/hole-in-the-wall). Share the address from the player, or copy the title link in the library.

- A link records speed, looping, paths and the focused-set view, and only those that differ from the defaults.
- A link opens paused at the beginning.
- The color theme follows the system. A light or dark override stays in your browser.

### Preview pictures

Link previews and library cards show the same still, drawn from the same compiled paths as the player.

- It is taken from the figure that brings the most dancers within reach of someone they did not start the figure beside: a reel, a chain or a change of partners, not a ring walking round.
- A figure counts for less the more library dances share it, and again once another dance’s picture shows that kind of movement.
- A longways dance of minor sets shows one of them.
- The floor lies on its side where that draws it larger.

## The player

The player makes no speech or music. Its only sound is an optional [metronome](#metronome).

### The floor

- **Dancers:** rectangles are men and ovals are women. The head shows which way a dancer faces.
- **Hands:** a line joins dancers who have taken hands, from the shoulder of the hand each one gives.
- **Size:** dancers are drawn large, and the figures keep them a body apart. Passing dancers brush shoulders without overlapping, and a standing couple steps back while another leads between them.
- **Colors:** each color follows one original couple through the dance. The colors differ in lightness as well as hue, so they stay distinct with color-vision deficiency.
- **Band:** a small bandstand marks where the band sits, and its arrow points “up”. It grows a little with the floor on larger screens. For a longways set it goes on the left when that makes the dancers larger, and otherwise at the top.
- **Fit:** the floor fills the space it has, with a margin just wide enough for a dancer.

The number on a dancer is the one a caller uses:

| Set | Numbers |
| --- | --- |
| Longways of minor sets | Ones and twos within each minor set for the current round. A couple waiting out at an end has no number and returns in the other role. |
| Three couples | The couple’s place each round. |
| Circles and mixers | The original couples. |

On a longways set of four or more couples, the four dots inside corners toggle **Focus on first set** (`focus=1`). It shows the first complete minor set nearest the band, plus a couple waiting out at that end. The dancers shown change as couples progress.

### Moves and calls

Each move goes by its call, the words a caller says for it, so the name on screen is the thing to say.

- **The move list** shows the move before on a faint line, the current move, and the next move in smaller type. It rolls up one place as each move begins.
- **The teaching instruction** for the current move sits under its name. Before the first move, its name and instruction appear together.
- **The list depends only on the place in the dance**, so it reads the same playing or paused. It is as tall as the dance’s longest move needs, so the names keep their places.
- **Position:** below the floor on portrait screens, and to the right of it on wide ones, including a phone held sideways.

When to call:

- The current move’s section of the timeline shows its counts, and a small notch marks when to speak.
- At that point a fine frame appears around the next move’s name, with a number on its edge counting down to when the dancers begin.
- When there are words to say, **Call now** appears above the frame, and the framed name is what to say.
- A dance that sets `calling.profile: teaching` shows the move’s full instruction in quotes inside the frame.
- Every move is framed and counted in every round. Rounds after the calls fade, and dances with calls turned off, keep the timing with nothing to say.

### Paths

A dotted line in each dancer’s color shows where they go in the rest of the current move, ending in an arrowhead. The dots stay in place and the dancer uses them up. A short tail behind each dancer shows the direction of travel.

Dancers who follow one another along a line, as in a ring or a turn, do not draw over each other:

- Each shows the path as far as an arrowhead a body-length behind the dancer in front, keeping an even pace with them.
- The leader of a line that comes back round to its own tail follows its last dancer the same way.
- The arrowhead waits while the dancer in front pauses, as partners do when they balance before a swing.
- When the dancer in front finishes or leaves the line, the arrowhead runs on to its own destination. It is let go as they begin to slow or turn away, so it does not hesitate first.
- An arrowhead speeds up gradually. It may stop short, as when it reaches the dancer it follows.
- A dancer who only crosses another’s line, or stands on it, does not cut it short.
- Who follows whom is settled once for each move, so a path never appears or disappears while the move is danced.

Turns as a couple are all drawn the same way, whether an elbow swing once round, a corner turn twice round or a swing: each dancer’s path runs to their partner, at the first point where their lines meet.

A **landing place** shows where a dancer finishes when the path does not: their own outline, softly lit in their color, where and how they will stand.

- A dancer has one when they wind round more than a lap and finish somewhere else, or facing another way, as in a swing.
- It appears as the move begins and lies under the dancers, so anyone standing there covers it.
- It fades only over the last of its dancer’s travel, so passing close to it mid-swing does not dim it.
- It is hidden with the paths.

### Motion

While the dance plays:

- Each move’s paths are drawn out from the dancers, all at the same speed, so a longer path takes longer. They are then tipped with their arrowheads, and an arrowhead shrinks away as its dancer arrives.
- Arms reach out as hands are taken and draw back as they let go.
- Dancers ease into and out of each start, stop and change of direction.
- Dancers who stand out of a move, or only step aside for it, are paler and show no path.

A paused floor shows the plain diagram. Exported GIFs include these touches.

Reduced motion turns off the drawing-out, the easing, the tails and the rolling of the move list, and advances the timeline in whole counts. Standing dancers stay paler.

### Controls

The large center button plays or pauses. Every other control is a small key with its name under it, in the same order at every screen size.

| Key | What it does |
| --- | --- |
| **Beat** | A switch for the [metronome](#metronome), off by default. |
| **Loop** | A switch, on by default. See [Looping](#looping). |
| **Restart** | Goes back to the lead-in. |
| **Back** | Returns to the start of the current move if it is underway, and otherwise to the move before. |
| **Next** | Goes to the next move. |
| **Paths** | A switch for paths and landing places. |
| **Speed** | ½×, ¾×, 1×, 1¼×, 1½× or 2×. Lit whenever it is not 1×. |
| **GIF** | See [GIF export](#gif-export). |

Switches are lit when on and struck through when off. The header has the book, which goes back to the library, the focus and theme buttons, and an info button for dances with source information. The browser’s Back button also returns to the library.

On the move list:

- Tap the current move to restart it, the next move to jump there, or the faint line above to go back.
- Swipe up anywhere on the names for the next move, or down for the one before. The names follow your finger. Let go past halfway, or flick, to step.

### Timeline

- The timeline shows one form. Dividers mark sections, and each segment spans one figure in proportion to its length.
- The playhead returns to the beginning for the next round. The counter starts at 1 each round.
- Hover to preview a move. While scrubbing, a tooltip follows the thumb with the move name and count.
- Navigation and links use whole counts.

Where the screen is wider than 960 px and taller than 540 px, the keys share the timeline’s row at its right end, in reach of a right thumb, and the move list is set larger. On smaller screens the keys sit below the timeline with Play in the middle.

### Looping

- The lead-in runs once, and the player continues into each form, keeping the progression.
- The rounds can end with dancers in one another’s starting places: a six-couple mixer finishes half a circle round. The loop then carries on from where everyone finished, and keeps going round until they are home.
- **Restart** returns everyone to their first places.
- Turn **Loop** off to stop on the final count of the current form.

### Metronome

**Beat** turns on a metronome you can hear and see while the dance plays.

- **Sound:** a tick on every count, higher on the first count of each bar, as `counts-per-bar` gives it. It follows the playback speed and counts in through the lead-in.
- **Sight:** the bandstand lights on every count, brighter on the first of a bar, and dims before the next.
- It stops when the dance is paused, and is never part of a GIF.
- The choice stays in your browser. It is not part of a shared link.
- Where a browser gives no sound, the bandstand still shows the beat.

### Keyboard

Everything can be done from the keyboard. The keys work wherever the focus is, so a button that was just clicked does not keep Space for itself. An open menu or dialog keeps its own keys until it closes.

In the library:

- The search box has the focus, and typing anywhere searches.
- The first match is picked. The arrow keys move the pick and Enter opens it.
- Escape clears the search and `/` returns to it.

In the player the keys follow video players where they have one for the same thing. Press `?` to see the list.

| Key | Does |
| --- | --- |
| Space or K | Play or pause |
| ← and → | Back or forward one count |
| ↑ or J, ↓ or L | Previous or next move |
| Home or 0 | Restart |
| 1 to 9 | Jump to tenths of the form |
| < and > | Slower or faster |
| R | Repeat: loop the dance |
| P | Show or hide paths |
| M | Metronome |
| F | Focus on the first set |
| G | Save a GIF |
| T | Color theme |
| I | Source and notes |
| / or Esc | Dance library |

The focused timeline moves one count at a time with the arrow keys.

## GIF export

Press **GIF** in the playback bar.

Every GIF of a dance is the same picture, whatever the player is showing:

- the whole set, with the band on the left, so a long set lies across the picture;
- paths drawn, in the dark theme, at double speed;
- the whole dance, continuing until every dancer is back in their starting place, so it repeats without a jump. Progressive dances need two or three passes through their rounds to get there;
- no lead-in and no playback controls. Tails start and end empty, so the loop closes on a clear floor.

While it renders:

- The GIF renders in the background. The floor and playback stay as they are, and nothing you change in the player alters the GIF.
- The key shows the percentage done, and cancels the export if pressed again.

When it is done:

- On a phone or tablet whose browser can share files, the GIF goes to the share sheet. Browsers open the share sheet only in answer to a tap, so a GIF that takes more than a few seconds turns the key into **Share** and waits for one.
- Everywhere else the GIF downloads.

Size:

- 20 frames a second.
- A longer dance gets a smaller picture, from 640 pixels down to 320. Only the longest then drop to a lower frame rate.
- One form stays under about 5 MB, and a whole dance aims for 24 MB.

Everything runs locally, including for your own files, using the bundled MIT-licensed [gifenc 1.0.3](https://github.com/mattdesl/gifenc) encoder.

## The offline file

`DanceScore.html` is the whole app in one file: the library, the player and the compiler. Double-click it in a modern browser. Everything runs locally.

- Choose a YAML file or drop it on the page, with any sibling figure libraries.
- A dance that is ready within 0.4 seconds, as library dances are, simply appears. A slower one, usually your own YAML while the compiler starts, brings up a loading screen with the dance’s title, or its filename. When the dance is ready the title lifts into the player’s heading word by word. Playback waits for the floor to appear.

### Bookmarks and reloading

Bookmark the address, for example `DanceScore.html?dance=my.dance.yaml&speed=0.75&paths=0`.

- The filename refers to the most recent selection with that name in this browser profile, for this copy of the app. The browser stores the selected YAML and libraries locally.
- Reloading reads the original files when the browser allows it.
- Otherwise the dance opens from the saved copy, and a **Read original** button in the header renews access where supported.
- To select the files again, go back to the library with the book button and use **Open file**.
- On another device, or after clearing browser storage, the link asks for the files.

## The dances

The library’s dances are in [`dances/`](dances/), one file each. The file name is the dance’s address in the hosted library, so renaming a file is all it takes to move a dance. Use stable filenames to keep shared links working.

| Dance | What to try |
| --- | --- |
| The Baby Rose | Contra by David Kaynor: a modern classic, often an evening's first contra |
| Simplicity Star | Contra by Tom Lehmann: a glossary dance meant for the first dance of an evening |
| The Windup | Contra by Tom Lehmann: do-si-do, then swing, first with a neighbor and then with a partner |
| Glossary Contra | Contra by Ted Sannella: the basic figures in turn, with the ladies chain over and back |
| Jefferson’s Reel | A beginners’ American longways: circles, stars, ones down the outside, then a line of four down the hall with an arch to progress |
| The Hole in the Wall | Casts, corner crossings, and progression in 48 counts |
| The Dashing White Sergeant | A Scottish ceilidh dance for lines of three: circle, set and turn, reels of three, then pass through to the next three |
| Yellow Stockings | Double corner turns, slipping down the middle and four changes |
| Toss the Duchess | The progressive [Official Bransle](https://www.pbm.com/~lindahl/dance/Official_Bransle.html) with one exchange per round |
| March of the Three Kings | [Old Dominion’s version](http://dominiondance.com/dance-terms-and-tips/carolans-welcome/) to O’Carolan’s Welcome, with estimated rehearsal counts |
| The Comical Fellow | The 40-bar dance with four claps and a half turn in each B section |
| The Physical Snob | Three couples take turns leading the set through poussettes and casts |
| Gay Gordons | The [progressive version](https://www.barndances.org.uk/detail.php?Title=English_Gay_Gordons), also called La Chapelloise, with balances and partner changes |

The Hole in the Wall follows [The Dancing Master, 1698](https://playforddances.com/dances/hole-in-the-wall/) and [Up A Double](https://www.upadouble.info/dance.php?id=HoleInTheWall). This interpretation uses right-shoulder crossings.

## Write a dance

A dance is one YAML file named `*.dance.yaml`. Start from the example at the top of this page.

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
| A longways set danced as one | The top couple sashays down the set and back, reels the set, and casts off to an arch at the foot, as in the [Virginia Reel](dances/virginia-reel.dance.yaml). |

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
- A figure’s `counts`, a section’s `counts` and `repeats` can each be a number or a formula of `couples`. A dance whose length depends on its size then states the size once. The Virginia Reel sets `repeats: couples`, and its reel and march take `8 * couples - 4` and `4 * couples + 8` counts by the library’s defaults.
- `tempo` is dancing counts per minute. `counts-per-bar` records the mapping to musical bars. A dance has one of each, and there is no music synchronization.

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

## Figure libraries

A dance loads libraries of its own relative to its file:

```yaml
libraries:
  - ./my.figures.yaml
```

A library can specialize a figure with an alias, and package a repeated passage as a sequence:

```yaml
format: dancescore-library/0.1
id: my-club/1
figures:
  left-first-three-changes:
    extends: three-changes
    defaults:
      first-pass: left
      hands: none
    call: 'Left first, {changes} changes'
  circles-both-ways:
    call: Circle both ways
    teaching: Circle left, then circle right.
    sequence:
      - circle-left
      - circle-right
```

- A library cannot silently replace an existing identifier.
- An alias inherits parameter schemas, defaults, instructions and geometry, and overrides what it names.
- A figure’s `call` is also its name in the player, so write the few words a caller would say. A figure without one is shown by its identifier.
- `call` and `teaching` can refer to parameters in braces. They are templates, not code.
- A figure names the movement it dances as its `motion`. Movements are library data too, so a new figure with new geometry needs only YAML.

### Sequences

- Each figure of a sequence is a move of its own in the player, with its own name, paths and place on the timeline.
- A sequence can set its figures’ parameters, as in `- neighbor-swing: {counts: 12}`, but takes none itself.
- **One call for the whole sequence:** give it a `call` and `teaching`. The words are said before its first figure and the rest are danced without a call, though each is still framed and counted in. A dance can time that call with `lead`. The library’s `partner-balance-and-swing` is `partner-balance` and a 12-count `partner-swing` under “Partner, balance and swing”.
- **One path for the whole sequence:** add `paths: whole` when its figures trace one continuous shape. The player draws each dancer’s path to the end of the sequence. `poussette-down` and `poussette-up` each show their two half poussettes as a single S.

### Where a figure is valid

The library says where and when each figure is valid, and the compiler enforces it.

- `formations` lists the formations it can be danced in. A figure of your own that names a `motion` must list them.
- `after` names a figure it must follow in the round, as `sashay-back` does with `reel-the-set`.
- `changes-partners` means it must end the round.

Aliases inherit all three and can override them. Beyond these, each movement only checks that dancers stand where it needs them.

### Editor support for your own library

The published dance schema lists only the built-in figures, so an editor using it flags figures from your own library. The app itself validates against both.

- `schemas/custom.schema.yaml` is a dance schema that includes `docs/custom-library/local.figures.yaml`. In a checkout, add your library to `tools/write_schemas.py` to generate one the same way.
- `schemas/library.schema.yaml` is the schema for writing a library.
- Examples: `docs/custom-library/custom.dance.yaml` and `docs/custom-library/local.figures.yaml`.

## Movements

A movement is the geometry behind figures: where each dancer stands and faces at every moment, and whose hands they hold. The compiler knows no movement by name.

The built-in ones are in [`src/dancescore/data/movements.yaml`](src/dancescore/data/movements.yaml). A library of your own can add `movements`, with `constants` and `functions` for them to share, beside its `figures`:

```yaml
movements:
  siding:
    parameters:
      shoulder:
        enum:
          - right
          - left
    set: pairs
    in-place: true
    dancers:
      - who: dancing
        let:
          across: partner - home
          aside: (-across[1], across[0]) * (ABREAST / 2 / length(across))
        at: home + (across / 2 + aside * (-1 if shoulder == 'right' else 1)) * sin(pi * u) ** 2
        facing: angle_to(home, partner)
```

| Key | Meaning |
| --- | --- |
| `parameters` | What a figure may set, each a JSON Schema. Every figure also sets `counts`. |
| `set` | The shape of set the movement is danced in. The shape checks that dancers stand where it needs them, and names them: their roles, a few values each, and the dancers they are related to. |
| `dancers` | Rules that place dancers. Each dancer takes the first rule whose `who` names one of their roles and whose `if` holds. `at` is where they stand and `facing` the way they face, as formulas of `u`, which runs from 0 to 1 through the movement. A dancer with no rule, or no `at` or `facing`, stays as they were. |
| `hands` | Rules for holds: `who` gives a hand to the dancer related to them as `with`, `when` that holds. `give` is the pair of hands, theirs and then the other’s, or `both`. |
| `let`, `each` | `let` holds values and functions the whole set shares, `each` those worked out for every dancer, and a rule’s own `let` those for the dancers it places. A function is written `name(arguments)`. Each can use the ones above it. |
| `require` | What must hold for the movement to be danced, with the message to give `else`. |
| `relations` | Names further dancers by a relation the shape gives, as the ladies chain does to find the dancer of the other role across the set. |
| `extends` | Takes everything but the parameters from another movement. Its `let` can fix a parameter of that movement, as `corner-turn` does with `turn`. |
| `in-place: true` | The dancers hardly leave their places, so all who move count as dancing. |
| `settle: false` | Leaves out the easing into a new facing over the first count, for a movement that makes its own turn. |

### Formulas

A formula is arithmetic: numbers, comparisons, `a if test else b`, and calls to the functions below and to the library’s own. It cannot reach anything else.

- A pair in brackets is a point, and points add, subtract and scale.
- A parameter is written with underscores for hyphens, and with one more at the end if Python reserves the word, as in `with_` and `return_`.

| In a formula | Meaning |
| --- | --- |
| `u`, `counts`, `n` | The moment, the length in counts, and the number of dancers in the set. |
| `home`, `turned`, `role` | Where the dancer began, the way they faced, and `men` or `women`. |
| `partner`, `neighbor`, … | Where a related dancer began. `role_of('partner')` is their role. |
| `here` | In `facing`, where the dancer stands now. |
| `track(v)` | Where the dancer stands at moment `v`. `heading(track, u)` is the way they walk. |
| `now('partner')` | Where a related dancer stands now. |
| `mix`, `rotate`, `polar`, `away`, `length`, `dist`, `angle_to`, `blend_angle` | Geometry. Angles for facing are in degrees clockwise from up the hall, and turns for `rotate` and `polar` in radians. |
| `ease`, `window`, `swell` | Easing: a smooth step, a rise and fall, and an arch that is wide early. |
| `sin`, `cos`, `tan`, `atan2`, `hypot`, `pi`, `degrees`, `radians`, `abs`, `min`, `max`, `round`, `int`, `floor`, `ceil` | As in Python. |

### Set shapes

| Set shape | Dancers | Names it gives |
| --- | --- | --- |
| `group` | Each set as it stands. | `centre` |
| `square` | Hands four. With `partners: true`, partners across from each other. With `rows: true` in a three couple set, the two couples its `rows` parameter names. | Roles `top`, `bottom`, `left`, `right`. Values `side` (-1 left, 1 right), `row`, `corner` (`first` or `second`), `centre`. Relations `partner` (across), `neighbor` (on the same side), `diagonal`. |
| `pairs` | Two dancers together, as `of` says: `partner`, `neighbor`, `men`, `women`, the `first` or `second` corners, or in a line of three the `right-partner` or `left-partner`. | Roles `dancing` and, for those left out of a set, `standing`. Relation `partner`, `centre`, `first`. Standing dancers have `aside` and `ahead`. |
| `ring` | Any set, in order round its middle. | `k`, `reach`, `bearing`, `step`, `even_reach`, `first`, `centre`. Relation `next`. |
| `couples-ring` | Couples side by side round one circle. | `k`, `member` (0 man, 1 woman), `couples`, `centre`. Relations `partner`, `previous`. |
| `sidelines` | Everyone in the two lines of a longways set. | Relation `below`. |
| `rows` | Three couples in longways places. | `side`, `row`. Relations `partner`, `below`. |
| `longways` | A whole longways set and its head couple, at the top, or with `below`, in the middle below the foot. | Roles `head`, `lines`. Values `side`, `row`, `rows`, `top`, `first`, `foot`. Relations `partner`, `reeler`. |
| `line-of-four` | Four in a line across the set. | Roles `middles`, `ends`. Value `side`. Relation `partner`. |
| `threes` | Lines of three facing each other. | `place` (0 middle, 1 right, -1 left), `middle`, `along`, `forward`, `ahead`, `travel`. Relation `on-right`. |

A new shape of set is the one thing that still needs Python: a function in `src/dancescore/movement.py` that finds the dancers and names them.

## Formations

A formation is how a set stands at the start and how each round is made up of it.

The built-in ones are in [`src/dancescore/data/formations.yaml`](src/dancescore/data/formations.yaml). A library of your own can add `formations` too:

```yaml
formations:
  becket:
    description: Two couples, each couple side by side facing the other.
    group: Set dances
    label: Becket
    couples: 2
    start:
      at: (-80 if (member == 0) == (unit == 0) else 80, 160 * unit)
      facing: 180 if unit == 0 else 0
```

| Key | Meaning |
| --- | --- |
| `start` | Places each dancer, with the formulas a movement uses. `unit` is the couple, counted from 0, `member` the dancer’s number within it, `units` the number of couples and `i` the dancer’s number in the whole set. In `facing`, `here` is where they stand. |
| `couples` | Fixes the size of the set. Without it a dance can ask for any number. |
| `unit`, `units` | `unit` lists the roles of the dancers who stand together, a man and a woman unless given. `units` is what to call them, as `threes-facing-threes` does. |
| `rounds` | How each round is made up and how it must end. See below. |
| `waiting` | What a couple waiting out at an end does: `face-in`, or `cross-over` to change sides as well. |
| `lengthwise: true` | Marks a long set down the room, which the player can show the first part of. |
| `group`, `label` | `group` is the heading the library page lists its dances under, and `label` a few words shown beside a dance’s title. The small plan of the set in the list is drawn from `start`. |

| `rounds` | Meaning |
| --- | --- |
| `home` (default) | One set whose dancers all finish where they began. |
| `minor-sets` | Neighboring units that face each other dance together and pass on, waiting a round at each end. |
| `to-the-bottom` | The top couple finishes at the bottom and the others a place up. |
| `next-partner` | Each woman finishes beside the next man. |

The compiler names no formation except the default, `two-couple-proper`. A new way for rounds to progress is the one thing here that still needs Python.

## Compiled dances

The compiler turns a dance into one timeline that the player, the GIF export and the preview pictures all draw from. Beyond poses and hands, it records:

| Field | Meaning |
| --- | --- |
| `places` | Each dancer’s place in the set, by round. It drives the numbers on the dancers and position colors. |
| `mixer-pairs` | In a mixer, the dancer indices paired in each round. |
| `dancing` (per move) | The dancers who dance the move. The rest stand out or only step aside. |
| `onward` (per move) | Dancers whose movement carries on past the move, each entry giving `dancers` and the count `until` which their path runs. A couple crossing over while waiting has one when the crossing outlasts the first figure. So do dancers who keep dancing through a `paths: whole` sequence. The player draws their whole path from the start. |
| `paths` (per move) | Dancers who follow one another along a line: for each such `dancer`, the `leaders` they follow and `cut`, how far along their own track the path is drawn at each frame of the move, counted in frames. The rule is in [`src/dancescore/paths.py`](src/dancescore/paths.py). |

## Develop

```sh
mise exec -- uv sync
mise exec -- uv run pytest
mise exec -- uv run ruff check .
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

### Publish

To publish a new dance, add a `*.dance.yaml` file and any sibling figure libraries to `dances/`.

Each push to `main`:

1. compiles and checks the dances;
2. builds the [listing](https://hnakrapunt.github.io/dancescore/dances/index.json), each dance’s compiled data under `compiled/`, the player page and the offline file;
3. runs the tests;
4. deploys to GitHub Pages.

The workflow sets `DANCESCORE_SITE_URL` to the public site root, so the build can render preview images with Chrome or Playwright Chromium and include their absolute URLs.

**Stale pages.** GitHub Pages lets browsers reuse a page for ten minutes, and a phone that restores a tab can show an older one for much longer. Each build therefore publishes its id in `build.txt`. An open page compares that with its own id when it loads and whenever its tab comes back into view, and reloads once if the site has moved on. A page showing a file from your device is left alone, because reloading it could ask for file permission again.

### Checks on published dances

A dance that compiles can still be wrong, so the build also checks every dance in `dances/`:

- No two dancers overlap at the size the player draws them. This is checked at the dance’s own size and, where the formation takes any number of couples, with 2, 3, 6 and 16.
- No couple waiting out a round is left facing out of the set.

A dance that fails stops the build, with the dancers and the count named. The checks are in [`src/dancescore/checks.py`](src/dancescore/checks.py).

### Tests

- **Their own dances.** The tests use dances in `tests/dances`, each made up to show one thing and named for it. The browser tests build their own app from them. They never read `dances/`, so the library can change without touching a test.
- **Driven by the library.** The tests ask the library what each figure allows: every figure is danced in each formation it lists, at several set sizes, and is refused everywhere else. Each test dance is also danced at other set sizes.
- **Also covered:** schema and compiler agreement, library inheritance and cycles, exact figure endpoints, progression and end effects for two through six couples, call lead-in and fading, output escaping, and headless playback. The browser tests drive the offline app and the website once they are built.
- **Speed.** The tests run on every core at once, about 35 seconds for the whole suite with the browser tests on a 14-core laptop. Add `-n 0` to run them one at a time, which is easier to follow when debugging a single test.

## Limits

The animation is a schematic floor pattern, not a biomechanical simulation or a proof that every movement is comfortable. Collision clearance, historical interpretation and real calling suitability need human review.

See [DESIGN.md](DESIGN.md) for the design and the path to broader figure and corpus coverage.
