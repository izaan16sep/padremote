# Island styles

M33.3 defines ten Island styles as pure data in
`server/padstudio/ui/island/styles.py` (K14). Each style is an immutable
`IslandStyleSpec`; `style_for(id)` returns the matching spec and falls back to
`float` for an unknown or malformed id. No images, QML, font files or extra
packages are used. The real Island, the Studio preview and the review harness
all read the same table.

A style controls the surface shape and corner radius, resting form, shadow,
outline, icon treatment, bar painter, font family, text case and density.
Colours still come from the active theme roles, so every style works with every
look. Changing the style never changes the look; the optional **Match colours**
button on the Island page applies only the suggested look listed below.

## The ten styles

| Id | Name | For people who like | Shape and resting form | Bars |
| --- | --- | --- | --- | --- |
| `notch` | Notch | iPhone and MacBook | joined to the edge, square on the edge side, pure black | solid line |
| `float` | Float | a soft frosted capsule | pill just below the edge (today's Island) | solid line |
| `twin` | Twin pods | status and activity apart | two pods: clock and battery on the left, music on the right | solid line in the right pod |
| `cards` | Cards | strong contrast, flat design | square-cornered light tile | segments |
| `fluent` | Fluent | looking like Windows 11 | 8 dp rounded rectangle, thin border | thin rounded line |
| `neon` | Neon | gaming set-ups | dark, 1 px glowing outline | glowing line |
| `paper` | Paper | warm, calm | cream, soft shadow, serif type | thin line |
| `pastel` | Pastel | cute, friendly | very round, soft colours | chunky round bar |
| `terminal` | Terminal | developers | square, monospace type (Consolas), text first | blocks, e.g. `[#####-----]` |
| `line` | Line | the smallest footprint | no box: text over the screen with a 2 px line | 2 px line |

### Spec values

| Id | shape | radius_scale | resting | bar | bar_height_dp | icon | type | case | outline | shadow | density | suggested_look |
| --- | --- | ---: | --- | --- | ---: | --- | --- | --- | --- | --- | --- | --- |
| `notch` | `notch` | 22 | `bar` | `solid` | 4 | `plain` | `system` | normal | none | no | normal | `contrast` |
| `float` | `pill` | 999 | `pill` | `solid` | 4 | `plain` | `system` | normal | none | no | normal | `midnight` |
| `twin` | `pill` | 999 | `pods` | `solid` | 4 | `plain` | `system` | normal | none | no | normal | `aurora` |
| `cards` | `rect` | 6 | `bar` | `segments` | 10 | `chip` | `system` | normal | none | yes | normal | `frost` |
| `fluent` | `rounded` | 8 | `bar` | `thin` | 3 | `chip` | `system` | normal | thin | no | normal | `aurora` |
| `neon` | `rounded` | 14 | `bar` | `glow` | 4 | `plain` | `system` | normal | glow | no | normal | `terminal` |
| `paper` | `rounded` | 18 | `bar` | `thin` | 3 | `plain` | `serif` | normal | none | yes | comfortable | `paper` |
| `pastel` | `rounded` | 30 | `pill` | `solid` | 10 | `plain` | `system` | normal | none | yes | normal | `frost` |
| `terminal` | `rect` | 2 | `bar` | `blocks` | 10 | `plain` | `mono` | upper | thin | no | compact | `terminal` |
| `line` | `bare` | 0 | `text` | `line` | 2 | `plain` | `system` | normal | none | no | compact | `midnight` |

Fonts are system fonts only: Segoe UI for `system`, Consolas for `mono`, and
the system serif family for `serif`. Outlines are painted with the theme's
`glow` role rather than a graphics effect. Resting is the existing Compact
state, not a separate drawing. A future `island_shape` value other than `auto`
overrides only the shape.

Notification bars use the style's bar painter. The volume bar uses the
`volume-2` icon and shows the value; when muted it swaps to the new
`volume-x.svg` glyph and keeps a non-colour distinction (C22). The brightness
bar uses the `sun` icon and the value. Bars appear in the Peek state for 1.6 s,
extend on repeated changes, return to the prior state, and are suppressed while
the Island is hidden for fullscreen, an app rule or the user, or while the
phone pad is active. They are controlled by `island_bar_volume` and
`island_bar_brightness`.

Volume changes are event-driven: `AudioVolumeWatcher` in
`server/padstudio/winapi/audio_volume.py` registers a read-only Core Audio
`IAudioEndpointVolumeCallback` on a dedicated MTA thread, and the callback is
marshalled to the UI thread with a queued Qt signal, so the volume bar appears
immediately. The existing 1 Hz hub-worker read remains as a silent fallback if
the endpoint callback cannot be registered (in that fallback only, the bar can
appear up to 1 s late). The listener is started during Island construction so
its one-time COM registration is primed before the idle measurement window.

## Review images

Each image below is the committed harness contact sheet for that style at 1.0x:
all eight looks × Resting, Volume bar, Brightness bar and Open. The 1.25x and
1.5x contact sheets and `report.json` are in `review/M33.3/`.

### Notch

![Notch style](review/M33.3/style_notch_1x.png)

### Float

![Float style](review/M33.3/style_float_1x.png)

### Twin pods

![Twin pods style](review/M33.3/style_twin_1x.png)

### Cards

![Cards style](review/M33.3/style_cards_1x.png)

### Fluent

![Fluent style](review/M33.3/style_fluent_1x.png)

### Neon

![Neon style](review/M33.3/style_neon_1x.png)

### Paper

![Paper style](review/M33.3/style_paper_1x.png)

### Pastel

![Pastel style](review/M33.3/style_pastel_1x.png)

### Terminal

![Terminal style](review/M33.3/style_terminal_1x.png)

### Line

![Line style](review/M33.3/style_line_1x.png)

## Verification (R56)

`python server/tools/ui_review.py --only styles --scales 1.0 1.25 1.5 --out docs/redesign/review/M33.3`
covers ten styles × eight looks × Resting, Volume bar, Brightness bar and Open
at three scales: 966 entries, 0 failures. It includes C31, C32, C1–C8, C17 and
C22, and compares `float` against the committed pre-M33.3 baseline captures at
all three scales for Resting and Open (six checks, all matching). The `float`
style remains today's Island pixel for pixel.

The owner-supplied reference drawing is committed verbatim as
`docs/redesign/island-styles-preview.html`. Manual/device acceptance of each
style remains pending with the owner.
