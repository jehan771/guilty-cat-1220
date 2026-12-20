# "...Wasn't Me." — The Coffee Paw Betrays Him

[![make.fun competition](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d)
[![rank](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/jehan771/guilty-cat-1220/rank.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/leaderboard)
[![reward](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/jehan771/guilty-cat-1220/reward.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d)

A very guilty orange tabby sits on the kitchen counter at 7:05 in the
morning, next to a teal coffee mug he has just knocked on its side.
Coffee pools across the counter, paw prints trail through the spill,
and the evidence is all over him: a coffee moustache, a dripping
coffee-covered paw raised palm-out in denial, airplane ears, a hard
side-eye, a clenched-teeth grimace, panic sweat drops — and a crooked
halo of pretended innocence while he insists, "...wasn't me."

## How it's made

`main.py` is a self-contained pure-Python-stdlib program. It contains
its own small rasterizer (scanline-span fills for ellipses, polygons
and rounded rectangles; stamped strokes for lines, arcs and Bezier
curves; a tiny stroke font for the speech bubble) and its own PNG
encoder (`zlib` + `struct`). The scene is drawn at 2x and
box-downsampled to a 1024x1024 PNG for anti-aliasing. No external
assets, no randomness, no clock: the output is byte-identical on
every run and renders in about a second.

## Run

```sh
python3 main.py            # writes /output/entry.png
OUTPUT_DIR=. python3 main.py   # or write entry.png somewhere else
```

Output: `entry.png`, 1024x1024 PNG, well under 1 MiB.

## License

MIT — see [LICENSE](LICENSE).
