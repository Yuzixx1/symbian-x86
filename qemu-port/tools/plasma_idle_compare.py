#!/usr/bin/env python3
"""Objective pixel comparison of two idle-screen renders.

Loads a real S60 idle reference and our idle render, crops the phone
display area from each, resamples both to 360x640, and prints simple
objective metrics: mean RGB, near-white pixel fraction, dominant hue
family, and a coarse 3x4 block brightness difference.

This reports measured pixel statistics only; it makes no claims about
artistic fidelity.

Usage:
    plasma_idle_compare.py [REF_PATH] [OUR_PATH]
    plasma_idle_compare.py --verify-tone [REF_PATH] [OUR_PATH]

Defaults:
    REF_PATH = /home/yuzi/.t3/userdata/attachments/9d743c6e-dd68-4562-bf05-4869719e23db-07f41fc7-192b-43cf-a70b-12a3cd8276a8.png
    OUR_PATH = /tmp/opencode/plasma_desktop_idle.png
"""

import colorsys
import sys

from PIL import Image

W, H = 360, 640
DEFAULT_REF = ("/home/yuzi/.t3/userdata/attachments/"
               "9d743c6e-dd68-4562-bf05-4869719e23db-"
               "07f41fc7-192b-43cf-a70b-12a3cd8276a8.png")
DEFAULT_OUR = "/tmp/opencode/plasma_desktop_idle.png"

NEAR_WHITE_MIN = 230   # all channels >= this counts as near-white
HUE_SAT_MIN = 0.15     # min saturation for a pixel to count toward hue
HUE_VAL_MIN = 0.10     # min value for a pixel to count toward hue

# --verify-tone targets for our idle render.
TARGET_MEAN_RGB = (21, 27, 27)
TONE_TOLERANCE = 18
TONE_HUE_FAMILIES = ("cyan", "blue")


def detect_display_crop(im):
    """Crop away surrounding black desktop/window padding.

    Finds the bounding box of pixels brighter than a small threshold.
    For an image that is already the phone display (no black padding)
    this returns the full image. If the content bounding box is close
    to 9:16 portrait, the dark parts *inside* it are real screen
    content and are kept.
    """
    gray = im.convert("L")
    bbox = gray.point(lambda v: 255 if v > 16 else 0).getbbox()
    if bbox is None:
        return im
    return im.crop(bbox)


def load_display(path):
    im = Image.open(path).convert("RGB")
    im = detect_display_crop(im)
    return im.resize((W, H), Image.LANCZOS)


def mean_rgb(im):
    h = im.histogram()
    n = W * H
    return tuple(round(sum(i * h[c * 256 + i] for i in range(256)) / n, 1)
                 for c in range(3))


def near_white_fraction(im):
    px = im.getdata()
    return sum(1 for r, g, b in px
               if r >= NEAR_WHITE_MIN and g >= NEAR_WHITE_MIN
               and b >= NEAR_WHITE_MIN) / (W * H)


HUE_FAMILIES = [
    ("red", 345, 15), ("orange/yellow", 15, 70), ("green", 70, 160),
    ("cyan", 160, 200), ("blue", 200, 260), ("magenta", 260, 345),
]


def dominant_hue_family(im):
    counts = {name: 0 for name, _, _ in HUE_FAMILIES}
    counted = 0
    for r, g, b in im.getdata():
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s < HUE_SAT_MIN or v < HUE_VAL_MIN:
            continue
        deg = h * 360
        for name, lo, hi in HUE_FAMILIES:
            in_range = (deg >= lo and deg < hi) if lo < hi else \
                       (deg >= lo or deg < hi)
            if in_range:
                counts[name] += 1
                counted += 1
                break
    if not counted:
        return "none (unsaturated image)", 0.0
    name = max(counts, key=counts.get)
    return name, counts[name] / counted


def block_lumas(im):
    """Mean luma of a 3 (cols) x 4 (rows) block grid."""
    gray = im.convert("L")
    bw, bh = W // 3, H // 4
    out = []
    for row in range(4):
        line = []
        for col in range(3):
            box = gray.crop((col * bw, row * bh,
                             (col + 1) * bw, (row + 1) * bh))
            h = box.histogram()
            n = bw * bh
            line.append(sum(i * h[i] for i in range(256)) / n)
        out.append(line)
    return out


def parse_args():
    args = sys.argv[1:]
    verify = bool(args) and args[0] == "--verify-tone"
    if verify:
        args = args[1:]
    ref_path = args[0] if len(args) > 0 else DEFAULT_REF
    our_path = args[1] if len(args) > 1 else DEFAULT_OUR
    return verify, ref_path, our_path


def verify_tone(ref_path, our_path):
    """Assert our idle tone sits within tolerance of the reference mean."""
    our = load_display(our_path)
    mean = mean_rgb(our)
    fam, frac = dominant_hue_family(our)

    print("our image:", our_path)
    print("mean RGB   measured=%s  target=%s" % (mean, TARGET_MEAN_RGB))
    print("dominant hue measured=%s (%.1f%% of saturated px)  "
          "target in %s" % (fam, frac * 100, "/".join(TONE_HUE_FAMILIES)))

    ok = True
    for name, m, t in zip(("R", "G", "B"), mean, TARGET_MEAN_RGB):
        delta = m - t
        passed = abs(delta) <= TONE_TOLERANCE
        ok = ok and passed
        print("  %s channel measured=%.1f target=%d delta=%+.1f "
              "tolerance=+/-18 -> %s"
              % (name, m, t, delta, "PASS" if passed else "FAIL"))
    hue_ok = fam in TONE_HUE_FAMILIES
    ok = ok and hue_ok
    print("dominant hue -> %s" % ("PASS" if hue_ok else "FAIL"))
    print("verify-tone: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main():
    verify, ref_path, our_path = parse_args()

    if verify:
        sys.exit(verify_tone(ref_path, our_path))

    ref = load_display(ref_path)
    our = load_display(our_path)

    print("ref image:", ref_path)
    print("our image:", our_path)
    print("mean RGB        ref=%s  ours=%s" % (mean_rgb(ref), mean_rgb(our)))
    print("near-white frac ref=%.4f  ours=%.4f"
          % (near_white_fraction(ref), near_white_fraction(our)))
    fam_r, frac_r = dominant_hue_family(ref)
    fam_o, frac_o = dominant_hue_family(our)
    print("dominant hue    ref=%s (%.1f%% of saturated px)  "
          "ours=%s (%.1f%%)" % (fam_r, frac_r * 100, fam_o, frac_o * 100))

    br, bo = block_lumas(ref), block_lumas(our)
    diffs = [[abs(br[r][c] - bo[r][c]) for c in range(3)] for r in range(4)]
    print("3x4 block luma ref/ours/diff (rows top->bottom):")
    for r in range(4):
        print("  " + "  ".join(
            "%5.0f/%5.0f/%5.0f" % (br[r][c], bo[r][c], diffs[r][c])
            for c in range(3)))
    flat = [d for row in diffs for d in row]
    print("block luma diff mean=%.1f max=%.1f"
          % (sum(flat) / len(flat), max(flat)))


if __name__ == "__main__":
    main()
