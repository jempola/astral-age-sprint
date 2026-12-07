#!/usr/bin/env python3
"""Astral Age Sprint entrypoint (standard library only).

Copies the pre-rendered 8-still sheet, keyframes.jpg -- made from
video.mp4 with the exact commands in the competition rules -- to
/output/entry.png and prints its path.
"""
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "entry.png")
    shutil.copyfile(os.path.join(HERE, "keyframes.jpg"), out)
    print(out)


if __name__ == "__main__":
    main()
