# ASCII Christmas tree 🎄

A 3D Christmas tree made of coloured characters that builds itself. It runs in your terminal or renders a
vertical video for Reels, TikTok and Shorts. One Python file, with NumPy and Pillow as its only dependencies.

<table>
  <tr>
    <td align="center"><img src="media/tree.gif" width="300" alt="ASCII Christmas tree building itself, MERRY CHRISTMAS title"></td>
    <td align="center"><img src="media/tree-showoffer.gif" width="300" alt="The same tree with the ShowOffer mark and showoffer.tech under it"></td>
  </tr>
  <tr>
    <td align="center"><code>python tree.py --record tree.mp4</code><br><a href="media/tree.mp4">MP4, 1080 × 1920</a></td>
    <td align="center"><code>python tree.py --record tree.mp4 --logo --footer showoffer.tech</code><br><a href="media/tree-showoffer.mp4">MP4, 1080 × 1920</a></td>
  </tr>
</table>

## What it does

The tree is a cloud of about 20 000 points in 3D. Each frame it turns the cloud, shades every point and keeps
the nearest point per character cell. The brightness of a point picks its character from a ramp
(`:;+*xX#%@` for needles, `oO0@` for baubles), and its colour is drawn in 24-bit colour.

It builds itself in this order:

| Time   | What appears                                                                  |
| ------ | ----------------------------------------------------------------------------- |
| 0.2 s  | the tree grows tier by tier from the bottom, with a bright growth front       |
| 1.9 s  | a snowy floor spreads out                                                     |
| 2.6 s  | a gold tinsel spiral that sparkles                                            |
| 3.4 s  | a string of lights that chase up the tree and colour the needles near them    |
| 4.8 s  | shiny baubles pop in, one at a time                                           |
| 7.4 s  | gifts with ribbons and bows drop in and bounce                                |
| 8.9 s  | the star lands with a flash and turning rays                                  |
| 9.8 s  | a big title (`MERRY CHRISTMAS`) with a moving shine                           |
| 11.4 s | optional: a logo that draws itself and a name in a pixel font, under the tree |

Snow falls all the time, in two layers: some flakes behind the tree, some in front. The video adds a soft glow
around the lights, the star and the text.

## Install

You need Python 3.10 or newer. For videos you also need [ffmpeg](https://ffmpeg.org/download.html).

```bash
git clone https://github.com/4thwithme/ascii-christmas-tree.git
cd ascii-christmas-tree
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

With [uv](https://docs.astral.sh/uv/) you can skip the install: put `uv run --with numpy --with pillow` in
front of every command below, in place of `python`.

ffmpeg: `brew install ffmpeg` (macOS), `sudo apt install ffmpeg` (Debian, Ubuntu), `winget install ffmpeg`
(Windows).

## Run it

In the terminal. Use a terminal with 24-bit colour (iTerm2, WezTerm, Kitty, Windows Terminal, GNOME
Terminal, VS Code). Make the window large. The build starts again every 24 s. Press `Ctrl-C` to quit.

```bash
python tree.py
```

As a video, 1080 × 1920, 16 s, 30 fps (about 40 s to render):

```bash
python tree.py --record tree.mp4
```

The version with the ShowOffer logo and name:

```bash
python tree.py --record tree-showoffer.mp4 --logo --footer showoffer.tech
```

A 12 s video, everything 1.33 times faster:

```bash
python tree.py --record tree-12s.mp4 --seconds 12 --speed 1.333
```

Your own text and music:

```bash
python tree.py --record tree.mp4 --title "HAPPY 2027" --footer "made by @you" --audio song.mp3
```

One frame as a PNG, to check a change fast:

```bash
python tree.py --still 14 frame.png
```

## Options

| Option                    | Default           | What it does                                                                         |
| ------------------------- | ----------------- | ------------------------------------------------------------------------------------ |
| `--record OUT.mp4`        |                   | render a video, not the terminal animation                                           |
| `--still SECONDS OUT.png` |                   | render the frame at this time                                                        |
| `--seconds N`             | `16`              | length of the video                                                                  |
| `--fps N`                 | `30`              | frames per second of the video                                                       |
| `--speed X`               | `1`               | play everything faster; `--seconds 12 --speed 1.333` gives a 12 s video              |
| `--size WxH`              | `1080x1920`       | video size; `1920x1080` gives landscape                                              |
| `--cols N`                | `120`             | character columns in the video: more columns give more detail and smaller characters |
| `--title TEXT`            | `MERRY CHRISTMAS` | big text above the tree; a long title goes on two lines; `""` for none               |
| `--footer TEXT`           | none              | name under the tree in a pixel font (`a-z 0-9 . , - _ / : ! ? @ # + '`)              |
| `--logo`                  | off               | draw the ShowOffer mark under the tree, beside the footer                            |
| `--audio FILE`            | none              | music for the video                                                                  |
| `--seed N`                | `7`               | another tree: needles, baubles and gifts in other places                             |

The tree has the same size with or without `--logo` and `--footer`. The logo and the name go two rows under
the floor. In a vertical video, the tree and the title stay inside the safe area. The top 10% and the bottom
22%, where TikTok, Reels and Shorts show their own buttons, stay free of them. The name sits just inside the
bottom band. A long footer changes to a thinner font. If it still does not fit, the script writes it as one
plain line. In a small terminal the tree gets smaller, so that the name fits under it.

## Change it with an AI assistant

[AGENTS.md](AGENTS.md) tells a coding assistant (Claude Code, Codex, Cursor and others) how the file is built.
It also gives the steps for common changes and how to check them. Open the folder and ask, for example:

- "Make the tree blue and silver, with white lights only."
- "Add a second tinsel spiral in red."
- "Replace the ShowOffer mark with my logo: a five-point star in purple."
- "Make the video square, 1080 × 1080, and 10 s long."

## Credits

- Inspired by a [Python point-cloud tree](https://www.instagram.com/p/DgDIAmzI96Y/) seen on Instagram.
- Made by [ShowOffer](https://showoffer.tech): GitHub stats as review-ready reports and share-ready cards.
- Fonts: [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) and
  [Inter Tight](https://github.com/rsms/inter-tight), SIL Open Font License 1.1.

Code: MIT licence ([LICENSE](LICENSE)).
