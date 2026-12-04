# Instructions for AI coding assistants

This repo is one script, `tree.py`, that draws a 3D ASCII Christmas tree. It plays in the terminal and renders
videos and PNG frames. Read this file before you change it.

## Rules

- Keep it one file. Do not add dependencies beyond `numpy` and `pillow`. ffmpeg is only for `--record`.
- Keep the per-frame work vectorized with NumPy. A Python loop over points is too slow at 30 fps. Loops over
  a small number of cells (star, title, logo) are fine.
- Keep both outputs working: the terminal (`play`, `ansi`) and the video (`Canvas`, `record`). Both use the
  same `render()`.
- Keep the defaults: `python tree.py --record x.mp4` must give the plain tree, with no logo and no footer.
- After every change, render frames and look at them (see "Check your change"). Do not report a change as
  done from the code alone.

## How a frame is made

1. `Scene.__init__` builds every point once, with a fixed seed. Each point has:
   - `pos`: position. y is up, and the tree stands on the floor at y = 0.
   - `nrm`: normal, for the shading.
   - `col`: base colour, RGB 0..1.
   - `grp`: group. This picks the character ramp and the special shading.
   - `t0`: the time the point appears.
   - `anim`: `STATIC`, `POP` (scales up from `ctr`) or `DROP` (falls and bounces).
   - `ctr`: the centre for `POP` and `DROP`.
   - `shiny`: specular strength.
   - `ph`: a random phase, for twinkle and chase.
2. `Layout` sizes everything for a grid of `C` × `R` cells, with `asp` = cell width / cell height
   (0.5 in a terminal).
   - It places the title at the top.
   - It fits the tree between the title and the bottom (`fit()`): `S` is the tree's scale in cells,
     and `cx`, `cy` are where its pivot goes on the screen.
   - The tree has the same size with or without `--logo` and `--footer`. The logo and name go two rows under
     the floor. In a video (`safe` given) the tree always leaves 10 rows under it for them (`reserve`).
   - Only if they do not fit there (a small terminal) does the tree get smaller.
   - A vertical video uses its full height: the title starts at 3.5% from the top, and the tree's base
     and the name are in the bottom band, where the apps show their buttons. That is on purpose.
3. `render(scene, layout, t)` returns three flat arrays of `R*C` cells:
   - `chars`: the character, as `ord(c) - 32`. 0 is an empty cell.
   - `color`: RGB 0..1.
   - `emit`: how much the cell glows in the video.

   The steps, in this order:
   1. It animates the points that are visible at time t.
   2. It adds the coloured light from the bulbs.
   3. It turns the camera (`a = 0.6 + 0.42 * t` around y, `TILT` down) and projects the points.
   4. It shades them: Lambert, a specular highlight, and fog at the back.
   5. It picks each character from the group's ramp (`RAMPS`, `GAIN`).
   6. It keeps the nearest point per cell (the depth buffer, `np.lexsort`).
   7. It draws the far snow, the star and rays, the near snow, the title, and then the logo and footer.

4. `ansi()` turns the arrays into one terminal frame. `Canvas.compose()` turns them into an RGB image: it
   draws a glyph atlas of the mono font, then adds a bloom made from `emit`.

## Where to change things

| You want to change                 | Change this                                                                                                                  |
| ---------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| When each part appears             | `T_TREE` … `T_BRAND` at the top. Keep the order, or the parts overlap.                                                       |
| Tree shape (height, width, tiers)  | `TREE_H`, `envelope()`, the tier loop in `Scene.__init__`                                                                    |
| Needle colours, snow on the tips   | the `col = ...` lines and the `snow` mask in the tier loop                                                                   |
| Light colours, how many, the chase | `BULB_COLORS`, `nb`, `bulb_light()`                                                                                          |
| Bauble colours, count, size        | `BAUBLE_COLORS`, `len(centres) == 24`, `rad = ...`                                                                           |
| Gifts                              | `GIFTS` (paper and ribbon colours), the box sizes, the radius `0.55`                                                         |
| Characters used                    | `RAMPS` (dark to bright, one string per group), `GAIN` (raise it if a group looks too dark)                                  |
| Light direction, camera            | `LIGHT`, `TILT`, `DIST`, the angle `a` in `render()`                                                                         |
| Star and rays                      | `star()`                                                                                                                     |
| Title text, look, shine            | `--title`, `title()`, `title_mask()` (two lines when one line would make the letters too small), `fit_size()`, `text_mask()` |
| Logo (the ShowOffer ring)          | `brand()`: the ring uses the favicon's angles (ink 12°–258°, accent 282°–348°, clockwise from 3 o'clock)                     |
| Footer colours                     | `GRADIENT`, `INK`, `ACCENT`                                                                                                  |
| Footer letters                     | `PIXEL_FONT`: 5 × 7 bitmaps, `#` = filled. Add a key to add a character.                                                     |
| Snow amount and speed              | `ns = 340` in `Scene.__init__`, `lay_snow()`                                                                                 |
| Video size, character size, glow   | `--size`, `--cols`, `Canvas` (`GaussianBlur(14)`, the bloom factor `1.6`)                                                    |
| Background                         | `self.bg` in `Canvas.__init__` (video only; the terminal keeps its own)                                                      |

## Recipes

- **New decoration** (candy canes, a second garland, …):
  1. Add a group id after `TRUNK`.
  2. Add its ramp to `RAMPS` and its gain to `GAIN`.
  3. Build its points in `Scene.__init__` with `add(...)`, and give them a `t0` inside the timeline.
  4. If it needs its own shading, add a branch in `render()` next to `grp == TINSEL`.
- **Your own logo in place of the ring**:
  1. Write a function like the ring part of `brand()`. Test each cell with a shape function in row units:
     `dx = (c - cx) * asp`, `dy = r - cy`.
  2. Keep `ring_w` in `Layout` equal to the logo's width in cells, so that the footer moves next to it.
- **Another aspect ratio**: change only `--size`. Then check that `Layout` still keeps the title and footer
  inside the frame.
- **Another font for the characters**: put a `.ttf` or `.woff2` in `fonts/` and put it first in `MONO`.
  Keep it monospaced.
- **No growth animation** (a still tree from frame 1): set every `t0` to 0. Better: add a flag that does this
  in `Scene`.

## Check your change

Render frames from the start, the middle and the end, and look at them:

```bash
python tree.py --still 1.2 /tmp/a.png
python tree.py --still 6 /tmp/b.png
python tree.py --still 14 /tmp/c.png --logo --footer showoffer.tech
```

For a change to the animation, render a short video and make a contact sheet:

```bash
python tree.py --record /tmp/t.mp4 --seconds 16
ffmpeg -v error -y -i /tmp/t.mp4 -vf "fps=1,scale=216:-1,tile=8x2" -frames:v 1 /tmp/sheet.png
```

To test the terminal path without a terminal, print one frame with the colour codes removed:

```bash
python -c "import re, tree; sc = tree.Scene(); lay = tree.Layout(120, 45, 0.5, 'MERRY CHRISTMAS', 'showoffer.tech', logo=True); c, col, _ = tree.render(sc, lay, 14.0); print(re.sub(r'\x1b\[[0-9;]*[mH]', '', tree.ansi(c, col, lay.C, lay.R)))"
```

Look for these problems:

- Text cut off at the edges.
- Text cut off at the top or bottom edge. The logo and name are meant to sit just under the tree.
- A different tree size with and without `--logo --footer`: compare the two `--still` frames.
- A side of the tree that is too dark: raise `GAIN`, or move `LIGHT` to the front.
- A group that disappears: check its `t0` and its ramp.
- `NaN` warnings from NumPy.

If you change the look, render the README media again:

```bash
python tree.py --record media/tree.mp4
python tree.py --record media/tree-showoffer.mp4 --logo --footer showoffer.tech
ffmpeg -v error -y -i media/tree.mp4 -vf "fps=12,scale=320:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" media/tree.gif
```

Do the same for `tree-showoffer.gif`. Keep each GIF under about 8 MB.
