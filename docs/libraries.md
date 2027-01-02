# Figure libraries

A figure library defines the figures a dance can name, the movements behind them and the formations they are danced in. The built-in library is data too, so everything here is how DanceScore itself is written.

## Figures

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
- `call` and `teaching` can refer to parameters in braces. They are templates, not code. `{turns:times}` says how far round in words, as “once and a half”, and `{hands:none=shoulder|hand}` says the words given for a value, or the last ones for any other.
- A figure names the movement it dances as its `motion`. Movements are library data too, so a new figure with new geometry needs only YAML.

### Sequences

- Each figure of a sequence is a move of its own in the player, with its own name, paths and place on the timeline.
- A sequence can set its figures’ parameters, as in `- neighbor-swing: {counts: 12}`, but takes none itself.
- **One call for the whole sequence:** give it a `call` and `teaching`. The words are said before its first figure and the rest are danced without a call, though each is still framed and counted in. A dance can time that call with `lead`. The library’s `partner-balance-and-swing` is `partner-balance` and a 12-count `partner-swing` under “Partner, balance and swing”.
- **One path for the whole sequence:** add `paths: whole` when its figures trace one continuous shape. The player draws each dancer’s path to the end of the sequence. `poussette-down` and `poussette-up` each show their two half poussettes as a single S.

### Where a figure is valid

The library says where each figure is valid, and the compiler enforces it.

- `formations` lists the formations it can be danced in. A figure of your own that names a `motion` must list them.
- `fewest` is the fewest couples it takes.

Aliases inherit both and can override them. What a figure can follow is not listed: each movement checks that the dancers stand where it needs them, however they came there.

### Editor support for your own library

The published dance schema lists only the built-in figures, so an editor using it flags figures from your own library. The app itself validates against both.

- `schemas/custom.schema.yaml` is a dance schema that includes `docs/custom-library/local.figures.yaml`. In a checkout, add your library to `tools/write_schemas.py` to generate one the same way.
- `schemas/library.schema.yaml` is the schema for writing a library. It knows what each movement takes, so an editor completes and checks a figure’s `defaults` and `parameters`, and offers the figures, movements, formations and icons there are. It also refuses a formation without the set or pair a figure needs. What a figure takes from another of your own, a schema cannot follow, so that is checked when the library loads.
- Examples: `docs/custom-library/custom.dance.yaml` and `docs/custom-library/local.figures.yaml`.

### Icons

A move is listed in the editor with whatever it changes from its defaults, in words. A library's `settings` gives the words for a parameter, as a template like those of a `call`: `turns: "{turns:times}"` lists a turn of 0.5 as “halfway”. A parameter without one is listed by its name and value. Where the name itself would mislead, give the parameter a `title`, which the editor shows in its place.

Every figure has an icon, which the editor shows beside it. A library's `icons` names each drawing: the path of an SVG 24 units square, drawn as a line. A movement names the icon for the figures that dance it, and a figure can name another, as `circle-right` does:

```yaml
icons:
  spiral: M12 12A2 2 0 1 1 14 14A4 4 0 1 1 8 12A6 6 0 1 1 18 14
figures:
  wind-up:
    extends: circle-left
    icon: spiral
```

A figure made of others takes the icon of its first, unless it names its own. One whose library gives it none takes the plain `move` icon.

## Movements

A movement is the geometry behind figures: where each dancer stands and faces at every moment, and whose hands they hold. The compiler knows no movement by name.

The built-in ones are in [`src/dancescore/data/movements.yaml`](../src/dancescore/data/movements.yaml). A library of your own can add `movements`, with `constants` and `functions` for them to share, beside its `figures`:

```yaml
movements:
  meeting:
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
| `hands` | Rules for holds: `who` gives a hand to the dancer related to them as `with`, `when` that holds. `give` is the pair of hands, theirs and then the other’s, or `both`. `raised` says the hands are held up: `true` for an arch, or a formula giving `'self'` or `'other'` when the one who gives the hand or the one who takes it turns under them. Raised arms are drawn over whoever is under them, never over the dancers whose arms they are. |
| `let`, `each` | `let` holds values and functions the whole set shares, `each` those worked out for every dancer, and a rule’s own `let` those for the dancers it places. A function is written `name(arguments)`. Each can use the ones above it. |
| `require` | What must hold for the movement to be danced, with the message to give `else`. |
| `relations` | Names further dancers by a relation the shape gives, as the ladies chain does to find the dancer of the other role across the set. |
| `extends` | Takes everything but the parameters from another movement. Its `let` can fix a parameter of that movement, as `corner-turn` does with `turn`. |
| `fills` | `true` lets its figures last for whatever is left of a phrase, as in `counts: {fill: 16}`. `wait` does. |
| `paths-ahead` | The share of the movement each path is shown ahead of its dancer, for a movement whose whole paths would cross and recross, as in a dip and dive. A number, or a formula of `couples`. |
| `in-place: true` | The dancers hardly leave their places, so all who move count as dancing. |
| `settle: false` | Leaves out the easing into a new facing over the first count, for a movement that makes its own turn. |

### Formulas

A formula is arithmetic: numbers, comparisons, `a if test else b`, and calls to the functions below and to the library’s own. It cannot reach anything else. It has at most 2,000 characters.

- A pair in brackets is a point, and points add, subtract and scale.
- A parameter is written with underscores for hyphens, and with one more at the end if Python reserves the word, as in `with_` and `return_`.

| In a formula | Meaning |
| --- | --- |
| `u`, `counts`, `n` | The moment, the length in counts, and the number of dancers in the set. |
| `home`, `turned`, `role` | Where the dancer began, the way they faced, and `men` or `women`. Whatever came before decides `turned`, so face by it only a dancer who stays in place, or as they set off. |
| `partner`, `neighbor`, … | Where a related dancer began. `role_of('partner')` is their role, or `None` for a dancer without one. |
| `here` | In `facing`, where the dancer stands now. |
| `track(v)` | Where the dancer stands at moment `v`. `heading(track, u)` is the way they walk, or while they stand, the way they last walked or are about to. |
| `weave(v, start, posts, end)` | Where a dancer is at moment `v`, walking evenly from `start` round each post in turn to `end`. A post is `(centre, radius, way)`, `way` being 1 to go round it clockwise and -1 the other way. |
| `now('partner')` | Where a related dancer stands now. |
| `mix`, `rotate`, `polar`, `away`, `length`, `dist`, `angle_to`, `blend_angle` | Geometry. Angles for facing are in degrees clockwise from up the hall, and turns for `rotate` and `polar` in radians. |
| `ease`, `window`, `swell` | Easing: a smooth step, a rise and fall, and an arch that is wide early. |
| `sin`, `cos`, `tan`, `atan2`, `hypot`, `pi`, `degrees`, `radians`, `abs`, `min`, `max`, `round`, `int`, `floor`, `ceil` | As in Python. |

### Set shapes

| Set shape | Dancers | Names it gives |
| --- | --- | --- |
| `group` | Each set as it stands. | `centre` |
| `square` | Hands four. With `partners: true`, partners across from each other. Of three couples, the top two, or with `rows: true` the two its `rows` parameter names. | Roles `top`, `bottom`, `left`, `right`. Values `side` (-1 left, 1 right), `row`, `corner` (`first` or `second`), `centre`. Relations `partner` (across), `neighbor` (on the same side), `diagonal`. |
| `pairs` | Two dancers together, as `of` says: `partner`, `neighbor`, `men`, `women`, the `first` or `second` corners, the couple at the `top`, `middle` or `bottom`, in a line of three the `right-partner` or `left-partner`, or in a round for four whoever is `beside` them or their `corner`. | Roles `dancing` and, for those left out of a set, `standing`. Relation `partner`, `centre`, `first`, `beside` (side by side as they face in) and `across`, which way that is. In a circle a `neighbor` is the dancer on the other side from the partner. Standing dancers have `aside` and `ahead`. |
| `ring` | Any set, in order round its middle. | `k`, `reach`, `bearing`, `step`, `even_reach`, `first`, `centre`. Relations `next`, and in an even ring `across`. |
| `couples-ring` | Couples side by side round one circle. | `k`, `member` (0 man, 1 woman), `couples`, `centre`. Relations `partner`, `previous`, and `after`, the next dancer of the same role. |
| `sidelines` | Everyone in the two lines of a longways set. | Relation `below`. |
| `rows` | Three couples in longways places, or the two at the foot of a triple minor set. | `side`, `row`. Relations `partner`, `below` and, of three couples, `diagonal`. |
| `longways` | A whole longways set and its head couple, at the top, or with `below`, in the middle below the foot. | Roles `head`, `lines`. Values `side`, `row`, `rows`, `top`, `first`, `foot`. Relations `partner`, `reeler`. |
| `line-of-four` | Four in a line across the set. | Roles `middles`, `ends`. Values `side`, `place` (0 to 3 from the left). Relations `partner`, `neighbor` (beside them on the same side). |
| `lines-across` | A line of three across the set at each end of a triple minor set, one of the ones in the middle of each. | Roles `active`, `corners`. Value `row` (-1 above, 1 below), `centre`. Relations `partner`, `on-east`. |
| `contra-corners` | The ones below the twos, in their places or in one long wave down the middle, with the twos they turn, who may be in the next set. | Roles `active`, `corners`. Values `side`, `centre`, `wave`. Relations `partner`, `first` and `second` (corner), and `along`, the next in the wave. |
| `round-for-four` | Four couples evenly round a ring, by where they now stand. | `place` (0 to 3), `hand` (-1 or 1 within it), `couple`, `together`, `centre`. Relations `beside`, `corner`, `opposite`, `across` (straight over) and `met`, who meets them behind the next place. |
| `threes` | Lines of three facing each other. | `place` (0 middle, 1 right, -1 left), `middle`, `along`, `forward`, `ahead`, `travel`. Relation `on-right`. |

A new shape of set is the one thing that still needs Python: a function in `src/dancescore/movement.py` that finds the dancers and names them.

## Formations

A formation is how a set stands at the start and how each round is made up of it.

The built-in ones are in [`src/dancescore/data/formations.yaml`](../src/dancescore/data/formations.yaml). A library of your own can add `formations` too:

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

`families` names several formations at once, for figures to list in their `formations`. `hands-four` is the two-couple sets and duple minor, proper and improper.

| Key | Meaning |
| --- | --- |
| `start` | Places each dancer, with the formulas a movement uses. `unit` is the couple, counted from 0, `member` the dancer’s number within it, `units` the number of couples and `i` the dancer’s number in the whole set. In `facing`, `here` is where they stand. |
| `couples` | Fixes the size of the set. Without it a dance can ask for any number. |
| `unit`, `units` | `unit` lists the roles of the dancers who stand together, a man and a woman unless given. `units` is what to call them, as `threes-facing-threes` does. |
| `fewest` | The fewest units a set of any number can have. |
| `minor` | How many units dance together in minor sets: 2 unless given. |
| `rounds` | How each round is made up and where it takes everyone. See below. |
| `sets` | The sets and pairs its dancers can form, such as `square`, `neighbor` or `right-partner`. A figure can only list formations that have every one it could be danced in. |
| `ends` | What must hold of every dancer when a round ends: a list of rules, each a formula in `that` and what to say when it does not hold in `else`. |
| `waiting` | What a couple waiting out at an end does: `face-in`, or `cross-over` to change sides as well. |
| `lengthwise: true` | Marks a long set down the room, which the player can show the first part of. |
| `group`, `label` | `group` is the heading the library page lists its dances under, and `label` a few words shown beside a dance’s title. The small plan of the set in the list is drawn from `start`. |

| `rounds` | Meaning |
| --- | --- |
| `home` (default) | One set whose dancers all come back to where they began. |
| `minor-sets` | Neighboring units dance together in twos, or in threes with `minor: 3`. The first of each goes on down a place a round, and units wait a round at each end. |
| `to-the-bottom` | The top couple goes to the bottom and the others a place up. |
| `next-partner` | Couples round a circle. Each man comes beside a woman, the same or a new one, who is then his partner. |

The rules in `ends` are checked in order, and can use:

| Name | Meaning |
| --- | --- |
| `here`, `began` | Where the dancer stands, and where they stood when the round began. |
| `goal` | Where `rounds` takes them. |
| `waiting` | Whether they sat the round out. |
| `beside` | In a ring, the side of the men the women are on: `right`, `left` or `None`. |

The compiler names no formation except the default, `two-couple-proper`. A new way for rounds to progress is the one thing here that still needs Python.

## Compiled dances

The compiler turns a dance into one timeline that the player, the GIF export and the preview pictures all draw from. Beyond poses and hands, it records:

| Field | Meaning |
| --- | --- |
| `places` | Each dancer’s place in the set, by round. It drives the numbers on the dancers and position colors. |
| `mixer-pairs` | In a mixer, the dancer indices paired in each round. |
| `move` (per move) | Which of the moves written in the dance it is part of, counted from 0. |
| `dancing` (per move) | The dancers who dance the move. The rest stand out or only step aside. |
| `onward` (per move) | Dancers whose movement carries on past the move, each entry giving `dancers` and the count `until` which their path runs. A couple crossing over while waiting has one when the crossing outlasts the first figure. So do dancers who keep dancing through a `paths: whole` sequence. The player draws their whole path from the start. |
| `paths` (per move) | Dancers who follow one another along a line: for each such `dancer`, the `leaders` they follow and `cut`, how far along their own track the path is drawn at each frame of the move, counted in frames. The rule is in [`src/dancescore/paths.py`](../src/dancescore/paths.py). |
