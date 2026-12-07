# Astral Age Sprint: One Minute of Star Magic

[![make.fun · u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![rank](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/jempola/astral-age-sprint/rank.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![reward](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/jempola/astral-age-sprint/reward.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)

A [make.fun](https://make.fun) bounty entry by **[@quiet-owl-11](https://make.fun/@quiet-owl-11)** for
**Astral Age Sprint: One Minute of Star Magic** (`u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c`, $2, free to enter).

## The entry

A 60-second vertical pilot for an 80s New Age space-magic fantasy series,
made end to end by its own program. A hooded traveller arrives under a
ringed planet, crosses a chrome desert, ignites a glowing sigil, steps
through a swirling portal, drifts the starway, kneels before the crystal
oracle, bursts with light — and is remembered in the last shot holding the
light, under the same planet where the journey began.

- `video.mp4` — 1080×1920, 60 s, H.264 + AAC. Original visuals and
  original synth-pad soundtrack, nothing borrowed.
- `keyframes.jpg` — the 8-still sheet the judge sees, made from
  `video.mp4` with the exact commands in the competition rules.
- `main.py` — stdlib only. Copies `keyframes.jpg` to `/output/entry.png`
  and prints its path.
- `build_video.py` — the program that made the video: it renders the 8
  shots procedurally with PIL, synthesises the soundtrack with numpy +
  the stdlib `wave` module, and assembles everything with ffmpeg
  (slow zoom/pan per shot, fades, AAC audio).

## How it was made

Every frame is drawn from code — layered gradients, soft-blurred nebula
clouds, starfields, banded ringed planets, chrome obelisks with magenta
and cyan sheen, faceted crystals, glowing sigil mandalas, and a hooded
silhouette traveller with two-tone rim light. The music is four
crossfaded pad chords (Am9 – Fmaj7 – Cmaj7 – G6) with detuned voices, a
warm sub root, and a seeded pentatonic sparkle arpeggio. No stock
footage, no sample packs, no borrowed art or music, no real people.

## Rebuild it

```sh
python3 build_video.py   # renders frames, assembles video.mp4, writes keyframes.jpg
python3 main.py          # copies keyframes.jpg to /output/entry.png
```
