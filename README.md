# DanceScore

[Open DanceScore](https://hnakrapunt.github.io/dancescore/) · [Try Hole in the Wall](https://hnakrapunt.github.io/dancescore/hole-in-the-wall?focus=1) · [Offline file](https://hnakrapunt.github.io/dancescore/DanceScore.html)

Write country dances as figure identifiers in YAML and open them in DanceScore as animated diagrams with caller prompts. Figure libraries own the defaults, movement semantics, teaching text, and short prompts. JSON Schema supplies editor completion and structural validation. The compiler checks choreography and timing.

The figure library supports two-couple sets, progressive duple-minor longways sets, three-couple sets, circles and partner-changing mixers. The library holds real dances only: historical interpretations, traditional dances and modern contras, each with its source.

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

Search the [dance library](https://hnakrapunt.github.io/dancescore/) by title, alternate name, tune, formation or number of couples. Try “Gay Gordons” for La Chapelloise. Dances are listed by the shape of the set. Where the page is wide enough for two side by side, each dance is a card with a still of its defining moment; on a narrower screen each is a row with a small plan of how the set starts, squares for men and dots for women. Select a title to play it, or use the download arrow for its YAML and “Figures” for a figure library it brings along. Your own dance opens from a link or a local file at the top of the page. The library is a page of its own at the site’s address, so it can be linked and bookmarked. During playback, the book goes to it, the browser’s Back button returns from a dance to it, and the folder opens a local file. Library dances are published already compiled, so they open at once. Your own YAML, from a file or a link, is compiled in your browser and stays on your device; the compiler is fetched the first time you open one.

Each hosted library dance has a shareable page such as [Hole in the Wall](https://hnakrapunt.github.io/dancescore/hole-in-the-wall), with its title and diagram available to link preview services. The link preview and the library card show the same moment, drawn from the same compiled paths as the player, so no path runs over another. It is taken from the figure that brings the most dancers within reach of someone they did not start the figure beside: a reel, a chain or a change of partners rather than a ring walking round. A figure counts for less the more library dances share it, and once another dance’s picture already shows that kind of movement. A longways dance of minor sets shows one of them, and the floor lies on its side where that draws it larger. Share the address from the player or copy the title link in the library.

To play a dance from another server, paste a public HTTPS link to the raw YAML into **Open URL**. The server must allow cross-origin reads (CORS). A `.dance.yaml` file can refer to up to eight sibling YAML libraries by simple filename. The player puts the source link in `?url=`, so avoid secrets or private access tokens.

Shared links record speed, looping, paths and focused-set view. Each link opens paused at the beginning. The counter starts at 1 each round and navigation uses whole counts. The color theme follows the system by default. Light and dark overrides stay in your browser.

## Open a dance offline

Double-click `DanceScore.html` in a modern browser. Choose a YAML file or drop it on the page. Select sibling figure libraries alongside the dance. Everything runs locally, including the compiler. A dance that is ready within 0.4 seconds, as library dances are, simply appears. One that takes longer, usually your own YAML while the compiler starts, brings up a loading screen. It previews a one-line YAML title when available, falling back to the filename, and when the dance is ready the title lifts into the player's heading word by word. Playback waits for the floor to appear.

Bookmark the resulting address, for example `DanceScore.html?dance=my.dance.yaml&speed=0.75&paths=0`. The address carries only the settings that differ from their defaults: speed, looping, paths and focus. The filename refers to the most recent successful selection with that name in this browser profile for this copy of the app. The browser stores the selected YAML and libraries locally.

Reloading reads the original files when the browser allows it. Otherwise the dance opens from a saved copy and a **Read original** button appears in the header, which renews access where supported. To select the files again, go back to the library with the book button and use **Open file**. On another device or after clearing browser storage, the link prompts for the files.

To build the reusable app from this checkout, run `uv run --locked python tools/build_app.py`. The first build uses curl to download a pinned Pyodide runtime and its Python packages. It checks their hashes and caches them under `build/browser`. Copy `build/DanceScore.html` anywhere. The static website goes in `build/site`.

To publish a new dance, add a `*.dance.yaml` file and any sibling figure libraries to `dances/`. Each push to `main` compiles and checks the dances, builds the [server listing](https://hnakrapunt.github.io/dancescore/dances/index.json), each dance's compiled data under `compiled/`, the player page and the offline library, runs tests, and deploys to GitHub Pages. Use stable filenames to keep shared links working. The Pages workflow sets `DANCESCORE_SITE_URL` to the public site root so the build can render preview images with Chrome or Playwright Chromium and include their absolute URLs.

GitHub Pages lets browsers reuse a page for ten minutes, and a phone that restores a tab can show an older one for much longer. Each build therefore publishes its id in `build.txt`. An open page compares that with its own id when it loads and whenever its tab comes back into view, and reloads once if the site has moved on. A page showing a file from your device is left alone, because reloading it could ask for file permission again.

## Playback

A small bandstand marks where the band sits, and grows a little with the floor on larger screens. For longways sets, the player puts it on the left when that makes the dancers larger. Otherwise it stays at the top. Its arrow marks the direction of “up” in both layouts.

The floor fits the available space automatically, with a margin just wide enough for a dancer. Rectangles represent men and ovals represent women. The heads show which way the dancers face. A line from shoulder to shoulder, drawn like the bodies’ outlines, joins dancers who have taken hands, from the shoulder of the hand each one gives. Dancers are drawn large, so the figures are laid out to keep them a body apart: passing dancers brush shoulders without overlapping, and a standing couple steps back while another leads between them. Each color follows one original couple through the dance. The colors differ in lightness as well as hue, so they stay distinct with color-vision deficiency. The number is the one a caller uses: in a longways set, ones and twos within each minor set for the current round, so a couple that waits out at the end has no number and returns in the other role. Three-couple sets number the couples by their place each round. Circles and mixers number the original couples. The player is silent: it generates no speech or music.

On longways sets of four or more couples, the four dots inside corners toggle **Focus on first set** (`focus=1`). This shows the first complete minor set nearest the band, plus the couple waiting out at that end when present. The visible dancers change as couples progress. Switch back to the full set at any time.

Each move goes by its call, the words a caller says for it, so the name on screen is the thing to say. The moves form a short list in dance order: the move before on a faint line, the current move, and the next move beneath it in smaller type. While the dance plays, the list rolls up one place as each move begins. The current move’s teaching instruction sits under its name. The list shows the same thing whether the dance is playing or paused: it depends only on the place in the dance. Before the first move, its name and instruction appear together. The list is only as tall as the dance’s longest move needs, so the names keep their places and the floor has the rest of the height. The moves sit below the floor on portrait screens and beside it on wide ones, including a phone held sideways. Beside the moves, the floor takes the rest of the width.

The current move’s section of the scrubber shows its counts, and the small notch marks when to speak. At that point a fine frame appears around the next move’s name, with a number on its edge counting down to the moment the dancers begin. When there are words to say, **Call now** appears above the frame, and the framed name is what to say. Only a dance that sets `calling.profile: teaching` has other words: the move’s full instruction, in quotes beneath the name and inside the same frame. Every move is framed and counted in every round. Rounds after the calls fade, and dances with calls turned off, keep the first round’s timing with nothing to say.

A dotted line in each dancer’s color shows where they go in the rest of the current move and ends in an arrowhead at their destination. The dots stay in place and the dancer uses them up. Dancers who follow one another along the same line for much of a move, as in a ring or a turn, each show the path to an arrowhead a body-length behind the dancer in front, which keeps an even pace with them. The leader of a line that comes back round to its own tail follows its last dancer in the same way. The arrowhead waits while the dancer in front pauses, as partners do when they balance before a swing. When the dancer in front finishes or leaves the line, the arrowhead runs on to its own destination. It is let go as the dancer in front begins to slow or turn away, so it keeps its pace and does not hesitate first. Wherever an arrowhead speeds up it does so gradually. It may stop short, as when it reaches the dancer it follows. Partners who turn each other follow one another to the first point where their lines meet, however far round the turn goes. That is settled once for each move, so a path never appears or disappears while the move is danced, and a dancer who only crosses another’s line or stands on it does not cut it short. Every turn as a couple is drawn the same way, whether an elbow swing once round, a corner turn twice round or a swing: each dancer’s path runs to their partner. A dancer who winds round more than a lap and finishes somewhere else, or facing another way, as in a swing, also has a landing place: their own outline, softly lit in their color, where and how they will stand. It appears as the move begins, lies under the dancers, so anyone else who stands there covers it, and stays as it is. It fades only over the last of its dancer’s travel, so passing close to it mid-swing does not dim it. Other paths need no landing place, since the arrowhead shows where they end. Landing places are part of the paths and are hidden with them. A short tail behind each dancer shows the direction of travel. Dancers ease into and out of each start, stop and change of direction.

While the dance plays, each move’s paths are drawn quickly out from the dancers, all at the same speed, so a longer path takes longer, and then tipped with their arrowheads, and an arrowhead shrinks away as its dancer arrives. Arms reach out as hands are taken and draw back as they let go. Dancers who stand out of a move, or only step aside for it, are paler than those who dance it and show no path; the compiled dance lists who dances each move as `dancing`. A paused floor shows the plain diagram, and exported GIFs include these touches. They are off when the system asks for reduced motion, apart from the paler standing dancers.

Reduced motion disables the easing, the tails and the rolling of the move list, and advances the scrubber in whole counts.

### Keyboard

Everything can be done from the keyboard, and the keys work wherever the focus is: a button that was just clicked does not keep Space for itself. An open menu or dialog keeps its own keys until it closes.

In the library the search box has the focus, and typing anywhere searches. The first match is picked. The arrow keys move the pick, Enter opens it, Escape clears the search and `/` returns to it.

In the player, the keys follow video players where they have one for the same thing. Press `?` to see the list.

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
| F | Focus on the first set |
| G | Save a GIF |
| T | Color theme |
| I | Source and notes |
| / or Esc | Dance library |

The large center button plays or pauses, as does Space. Every other control in the bar is a small key with its name under it, in the same order at every screen size: **Loop**, **Restart** and **Back** before Play, then **Next**, **Paths**, **Speed** and **GIF**. Loop and Paths are switches: lit when on and struck through when off. Speed offers ½×, ¾×, 1×, 1¼×, 1½× and 2×, and is lit whenever it is not 1×. Back returns to the start of the current move if it is underway, and otherwise to the move before. Restart goes back to the lead-in. The left and right arrow keys step one count, and the up and down arrow keys step between moves.

Tap the current move to restart it, the next move to jump there, or the faint line above to go back to that move. You can also swipe up anywhere on the names for the next move, or down for the one before. The names follow your finger. Let go past halfway, or flick, to step. The folder opens another file. Dances with source information have an info button in the header.

Looping is on by default. The lead-in runs once, and the player continues into each form, preserving progression through the compiled rounds. The rounds can end with the dancers in one another’s starting places: a six-couple mixer finishes half a circle round. The loop then carries on from where everyone finished instead of sending them back to the start, and keeps going round until they are home. Restart returns everyone to their first places. Turn **Loop** off to stop on the final count of the current form. Shared links record that choice.

The timeline shows one form. Where the screen is wider than 960 px and taller than 540 px, the keys share the timeline's row at its right end, in reach of a right thumb, and the move list is set larger. Wherever the move list sits beside the floor, it is on the right, above those keys. On smaller screens the keys sit below the timeline with Play in the middle. The keys keep the same order everywhere. Dividers mark sections and each segment spans one figure in proportion to its duration. The playhead returns to the beginning for the next round. Hover to preview a move. While scrubbing, the tooltip follows the thumb and shows the move name and current count. The focused timeline moves one count at a time with the arrow keys.

## GIF export

Press **GIF** in the playback bar. Every GIF of a dance is the same picture, whatever the player is showing: the whole set with the band on the left, so a long set lies across the picture, with paths drawn, in the dark theme, at double speed. It covers the whole dance and keeps going until every dancer is back in their starting place, so it repeats without a jump. Progressive dances need two or three passes through their rounds to get there.

The GIF renders in the background. The floor and playback stay as they are, and you can keep using the player. The key shows the percentage done and cancels the export if pressed again. Nothing you change in the player while it renders alters the GIF.

On a phone or tablet whose browser can share files, the finished GIF goes to the share sheet, so it can be sent straight to a chat or saved from there. Browsers open the share sheet only in answer to a tap, so a GIF that takes more than a few seconds turns the key into **Share** and waits for one. Everywhere else the GIF downloads.

It leaves out the lead-in and playback controls. Tails start and end empty, so the loop closes on a clear floor. The GIF plays at 20 frames a second. To keep the file easy to share, a longer dance gets a smaller picture, from 640 pixels down to 320, and only the longest then drop to a lower frame rate. One form stays under about 5 MB and a whole dance aims for 24 MB. Everything runs locally, including for uploaded files, using the bundled MIT-licensed [gifenc 1.0.3](https://github.com/mattdesl/gifenc) encoder.

## The dances

The library’s dances are in [`dances/`](dances/), one file each. The file name is the dance’s address in the hosted library, and this table goes by title, so renaming a file is all it takes to move a dance.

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
| La Chapelloise | [Progressive Gay Gordons](https://www.barndances.org.uk/detail.php?Title=English_Gay_Gordons) with balances and partner changes |

The Hole in the Wall follows [The Dancing Master, 1698](https://playforddances.com/dances/hole-in-the-wall/) and [Up A Double](https://www.upadouble.info/dance.php?id=HoleInTheWall). This interpretation uses right-shoulder crossings.

## Write a dance

A dance is one YAML file named `*.dance.yaml`. Start from the example at the top of this page.

To see it, open DanceScore, on the website or from the offline file, and drop the dance on the page or choose it with **Open file** at the top of the library. Select any sibling figure libraries together with the dance. The compiler runs in your browser and checks the dance as it opens: first its structure against the JSON Schema, then the choreography, including timing, progression and that fixed sets return home. An error names the problem and leaves the previous dance on screen. Warnings, such as a call that may overrun, appear above the player. After editing, reload the page. It reads the file again where the browser allows it, and otherwise shows its saved copy until you open the file again.

## Validate while you write

For completion, default values, hover descriptions and validation in your editor, point a YAML language server at the published schema. Put this modeline on the first line of the dance:

```yaml
# yaml-language-server: $schema=https://hnakrapunt.github.io/dancescore/schemas/dance.schema.yaml
```

This works in any editor that runs `yaml-language-server`, such as VS Code with the YAML extension or Neovim with `yamlls`. The schemas are JSON Schema draft-07 written in YAML. `dance.schema.yaml` covers dances that use the built-in figures and `library.schema.yaml` covers figure libraries. In a checkout, a relative path such as `../schemas/dance.schema.yaml` works too, as the library’s dances show.

The schema checks structure, figure identifiers and parameters. The app checks the choreography itself when it opens the dance.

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

The built-in vocabulary includes circles, partner back-to-back, two-hand and single-hand partner turns, setting, long lines forward and back, three/four changes, right- and left-hand stars, and waiting. For contra dances in an improper duple minor there are neighbor and partner balances and swings, and the two together under one call, neighbor do-si-dos and allemandes, the ladies chain and a circle of three quarters. A swing on the side of the set finishes facing across with the lady on the right. In a ladies chain the women pull by the right, and each man wheels the woman who arrives round to the left at his side, both facing the same way, until they face across. In a duple minor the ones can go down the outside and back, and a line of four can walk down the hall and progress with the ones arching for the twos. For a longways set danced as one, such as the [Virginia Reel](dances/virginia-reel.dance.yaml), the top couple can sashay down the set and back, reel the set and cast off to an arch at the foot. The dance schema lists every identifier with its description, and your editor offers them as completions. The default is a full turn/circle, eight counts for most traveling figures, four for setting/waiting, and four counts per change in the named three/four-change aliases. If you override the number of changes, also set the intended duration.

Load local libraries relative to the dance file:

```yaml
libraries:
  - ./my.figures.yaml
```

An alias can specialize a figure, and a sequence can package a repeated passage:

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

Custom libraries cannot silently replace existing identifiers. Aliases inherit parameter schemas, defaults, instructions, and geometry, while overriding named values.

Each figure of a sequence is a move of its own in the player, with its own name, paths and place on the timeline. A sequence can set the parameters of its figures, as in `- neighbor-swing: {counts: 12}`, but takes none itself. Give a sequence a `call` and `teaching` of its own and it is called once: the words are said before its first figure and the rest are danced without a call, though each is still framed and counted in. A dance can time that one call with `lead`. Without them every figure in the sequence keeps its own call. The library’s `partner-balance-and-swing` is written this way, as `partner-balance` and a 12-count `partner-swing` under the call “Partner, balance and swing”.

Add `paths: whole` to a sequence whose figures trace one continuous shape. The player then draws each dancer’s path from where they are to the end of the sequence, not one figure at a time. The library’s `poussette-down` and `poussette-up` are drawn this way, so each shows its two half poussettes as a single S.

The library also says where and when each figure is valid, and the compiler enforces what it says. A figure lists the `formations` it can be danced in. It can name a figure it must come `after` in the round, as `sashay-back` does with `reel-the-set`, and it can say it `changes-partners`, which means it must end the round. Aliases inherit all three and can override them. A figure of your own that names a `motion` must list its formations. Beyond these rules, each movement only checks that dancers stand where it needs them.

A figure’s `call` is also its name in the player, so write it as the few words a caller would say; a figure without one is shown by its identifier. Instruction and call templates can reference resolved parameters; they are not executable code. A figure names the movement it dances as its `motion`. Movements are library data too, described in the next section, so a new figure with new geometry needs only YAML.

The app loads a local library with the dance and validates against both. The published dance schema lists only the built-in figures, so an editor using it flags figures that come from your own library. `schemas/custom.schema.yaml` is a dance schema that includes `docs/custom-library/local.figures.yaml`. In a checkout, add your library to `tools/write_schemas.py` to generate one the same way. Library-authoring schema: `schemas/library.schema.yaml`. Examples: `docs/custom-library/custom.dance.yaml` and `docs/custom-library/local.figures.yaml`.

## Movements

A movement is the geometry behind figures: where each dancer stands and faces at every moment, and whose hands they hold. The compiler knows no movement by name. The built-in ones are in [`src/dancescore/data/movements.yaml`](src/dancescore/data/movements.yaml), and a library of your own can add `movements`, with `constants` and `functions` for them to share, beside its `figures`:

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

- `parameters` are what a figure may set, each a JSON Schema. Every figure also sets `counts`.
- `set` is the shape of set the movement is danced in. The shape checks that the dancers stand where it needs them, and names them: their roles, a few values each, and the dancers they are related to.
- `dancers` are rules that place dancers. Each dancer takes the first rule whose `who` names one of their roles and whose `if` holds. `at` is where they stand and `facing` the way they face, as formulas of `u`, which runs from 0 to 1 through the movement. A dancer with no rule, or no `at` or `facing`, stays as they were.
- `hands` are rules for holds: `who` gives a hand to the dancer related to them as `with`, `when` that holds. `give` is the pair of hands, theirs and then the other’s, or `both`.
- `let` holds values and functions the whole set shares, `each` those worked out for every dancer, and a rule’s own `let` those for the dancers it places. A function is written `name(arguments)`. Each can use the ones above it.
- `require` lists what must hold for the movement to be danced, with the message to give `else`.
- `relations` names further dancers by the name of a relation the shape gives, as the ladies chain does to find the dancer of the other role across the set.
- `extends` takes everything but the parameters from another movement. Its `let` can fix a parameter of that movement, as `corner-turn` does with `turn`.
- `in-place: true` says the dancers hardly leave their places, so all who move count as dancing. `settle: false` leaves out the easing into a new facing over the first count, for a movement that makes its own turn.

A formula is arithmetic: numbers, comparisons, `a if test else b`, and calls to the functions below and to the library’s own. It cannot reach anything else. A pair in brackets is a point, and points add, subtract and scale. A parameter is written with underscores for hyphens, and with one more at the end if Python reserves the word, as in `with_` and `return_`.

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

A formation is how a set stands at the start and how each round is made up of it. The built-in ones are in [`src/dancescore/data/formations.yaml`](src/dancescore/data/formations.yaml), and a library of your own can add `formations` too:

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

- `start` places each dancer with the formulas a movement uses. `unit` is the couple, counted from 0, `member` the dancer’s number within it, `units` the number of couples and `i` the dancer’s number in the whole set. In `facing`, `here` is where they stand.
- `couples` fixes the size of the set. Without it a dance can ask for any number.
- `unit` lists the roles of the dancers who stand together, a man and a woman unless given, and `units` what to call them, as `threes-facing-threes` does.
- `rounds` says how each round is made up and how it must end. `home` is one set whose dancers all finish where they began, and is the default. In `minor-sets`, neighboring units that face each other dance together and pass on, waiting a round at each end. In `to-the-bottom`, the top couple finishes at the bottom and the others a place up. In `next-partner`, each woman finishes beside the next man.
- `waiting` is what a couple waiting out at an end does: `face-in`, or `cross-over` to change sides as well.
- `lengthwise: true` marks a long set down the room, which the player can show the first part of.
- `group` is the heading the library page lists its dances under, and `label` a few words shown beside a dance’s title. The small plan of the set in the list is drawn from `start`.

The compiler names no formation except the default, `two-couple-proper`. A new way for rounds to progress is the one thing here that still needs Python.

## Phrasing, progression, and calls

Use `sections` instead of `sequence` when recording phrasing:

```yaml
sections:
  - label: A1
    counts: 16
    sequence:
      - circle-left
      - circle-right
```

A declared section duration is checked against its expanded figures. A figure’s `counts`, a section’s `counts` and `repeats` can each be a number or a formula of `couples`, the number in the set, so a dance whose length depends on its size states the size once. The [Virginia Reel](dances/virginia-reel.dance.yaml) is written this way: `repeats: couples`, and a reel and a march that take `8 * couples - 4` and `4 * couples + 8` counts by the library’s defaults. Labels need not be A1/A2/B1/B2. `counts-per-bar` records the mapping to musical bars; `tempo` always means dancing counts per minute. This version uses one tempo and one bar mapping per dance, with no music synchronization.

The English country library sets `count-step: 0.25` for figure and section durations, call leads, and minor marks on the timer ring. A library can specify `count-step: 0.5` or `count-step: 1` at its top level to require half or whole counts. The largest declared increment applies across the dance. Movement stays smooth. Pausing holds the start of the current count, and scrubbing and links use whole counts.

The defaults are `formation: two-couple-proper`, `tempo: 112`, `repeats: 4`, and `counts-per-bar: 2`. The compiler prepares `repeats` rounds for progression. The interactive timeline always shows one form and the loop button controls whether playback continues. Duple-minor sets, circles and `longways-proper` take 2–16 couples and default to four. With `formation: circle`, partners stand side by side facing in. The band is at the top of the diagram.

In `three-couple-proper` and `longways-proper`, the whole set dances together and each round ends with the top couple at the bottom and every other couple one place up: 2, 3, 1 for three couples. `reel-the-set` takes four counts a turn, so its default length is `8 * couples - 4` counts, and it is followed by `sashay-back`. `cast-off-and-arch` defaults to `4 * couples + 8`. In `circle-mixer` and `double-circle-mixer`, finish each round with one exchange (`toss` or `turn-under`, respectively). Numbers and the default couple colors stay with the original dancers. Each man meets the next woman in sequence, wrapping from the last to the first. The compiled `mixer-pairs` lists dancer indices by round.

Dance authors can set `appearance.color-by` to `couple`, `role` or `position`. Position colors follow the dancers’ roles in each form. Couples waiting out are gray. The compiled `places` lists each dancer’s place in the set by round. It drives those colors and the numbers on the dancers.

In `threes-facing-threes`, `couples` counts lines of three: a man between two women, each line facing another down the room. A line passes through the one it faces each round, and at either end turns about and waits a round. The middle dancer’s right and left partners are whoever stands on that side as the line faces.

Duple-minor end effects are explicit: an unpaired couple waits out a round and reverses progression direction for re-entry. In improper formation, that couple crosses over during the first eight counts waiting out. When those counts span more than one figure, the compiled move lists the couple under `onward` with the count their crossing ends, and the player draws their whole path from the start. `onward` is a list, each entry giving `dancers` and the count `until` which their path runs. A figure in a `paths: whole` sequence adds an entry for the dancers who keep dancing in the next figure. A move in which dancers follow one another along a line lists them under `paths`: for each such `dancer`, the `leaders` they follow and `cut`, how far along their own track the path is drawn at each frame of the move, counted in frames. The player and the card previews both draw from it. The rule is in [`src/dancescore/paths.py`](src/dancescore/paths.py). Movements continue in place through the timeline; progression never resets the picture. Other end-effect conventions require future formation definitions.

```yaml
calling:
  profile: concise      # or teaching, for full explanations
  fade-after: 4         # number of rounds with prompts; 0 disables calls
  lead: 2               # optional fixed lead for all calls, in counts
  speech-rate: 180      # estimated spoken words/minute
```

Omit `calling.lead` for automatic timing. Calls start two counts early by default. Longer prompts get extra time based on tempo and speech rate, aiming to finish half a count before the movement. At the default tempo, “Circle left” gets two counts and “Partner, back to back” gets three. To give a single call four counts, write `- partner-back-to-back: {lead: 4}`. This overrides the dance setting without changing the movement duration.

Calls before the first movement play during the lead-in. Overlaps and estimated overruns produce warnings, which the app shows above the player.

## Validation and development

```sh
mise exec -- uv sync
mise exec -- uv run pytest
mise exec -- uv run ruff check .
mise exec -- uv run playwright install chromium
mise exec -- uv run python tools/build_app.py
DANCESCORE_BROWSER_TESTS=1 mise exec -- uv run pytest
```

A dance that compiles can still be wrong. The build also checks that no two dancers overlap at the size the player draws them, at the dance’s own size and, where the formation takes any number of couples, with 2, 3, 6 and 16, and that no couple waiting out a round is left facing out of the set. A dance that fails stops the build, with the dancers and the count named. The checks are in [`src/dancescore/checks.py`](src/dancescore/checks.py).

The tests have dances of their own in `tests/dances`, each made up to show one thing and named for it, and the browser tests build their own app from them. They never read `dances/`, so the library can change without touching a test. To build from another folder, run `tools/build_app.py --dances <folder> --out <folder>`.

The tests run on every core at once, about 25 seconds for the whole suite with the browser tests on a 14-core laptop. Add `-n 0` to run them one at a time, which is easier to follow when debugging a single test.

`mise.toml` pins the local development tools and `uv.lock` pins dependencies. After changing a figure library, run `mise exec -- uv run python tools/write_schemas.py` to regenerate `schemas/`. A test fails while they are out of date.

The tests ask the library what each figure allows: every figure is danced in each formation it lists, at several set sizes, and is refused everywhere else, and each test dance is danced at other set sizes. Tests also cover schema and compiler agreement, library inheritance and cycles, exact figure endpoints, progression and end effects for two through six couples, call lead-in and fading, output escaping, and headless playback. The browser tests also drive the offline app and the website once they are built.

The animation is a schematic floor pattern, not a biomechanical simulation or a proof that every movement is comfortable. Collision clearance, historical interpretation, and real calling suitability need human review. See [DESIGN.md](DESIGN.md) for the path to broader figure and corpus coverage.
