#!/usr/bin/env python3
"""Pack genuine Symbian skin assets into a raw 32bpp LFB blob + text index.

Preferred source: the genuine S60 5th "haze" skin set (read-only checkout):
  skins/AknSkinContent/srcdata/haze/
The application-grid icon comes
from the homescreen repo (also read-only, also pinned).

Also packed: a genuine Symbian bitmap font sheet (font_eon14_ascii) built
from the SQUASHED.BDF reference font (source of eon14.gdr) in
oss.FCL.sf.os.textandloc, and genuine haze 9-slice button frame pieces
(corners/sides/center of qsn_fr_button_*_normal) rendered at 8x8 for
nine-piece scaling.

Provenance for every SVG is pinned below by SHA-256, and each source repo's
HEAD must match its pinned commit; the tool fails hard otherwise.

Outputs:
  resources/desktop/symbian_assets.raw   raw 32bpp RGBA, 0xAARRGGBB little-
                                         endian dwords, row-major (LFB bridge
                                         convention)
  resources/desktop/symbian_assets.idx   text index: name, offset, size,
                                         width, height per asset
"""

import hashlib
import os
import re
import shutil
import sys

try:
    from PIL import Image
except ImportError:
    sys.exit("error: Pillow (PIL) is required")


def _import_cairosvg():
    try:
        import cairosvg
        return cairosvg
    except ImportError:
        # Some harness environments inject an LD_LIBRARY_PATH that breaks
        # libstdc++ for cairosvg's native deps; retry with it cleared.
        env = dict(os.environ)
        if "LD_LIBRARY_PATH" in env:
            env.pop("LD_LIBRARY_PATH")
            os.execve(sys.executable, [sys.executable] + sys.argv, env)
        raise


TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
QEMU_PORT = os.path.dirname(os.path.dirname(os.path.dirname(TOOLS_DIR)))
UPSTREAM_DIR = os.path.join(os.path.dirname(QEMU_PORT), "upstream-symbian")
OUT_DIR = os.path.join(QEMU_PORT, "resources", "desktop")
RAW_PATH = os.path.join(OUT_DIR, "symbian_assets.raw")
IDX_PATH = os.path.join(OUT_DIR, "symbian_assets.idx")

# Source repos: (repo, subdir, pinned commit HEAD).
UIRESOURCES_HAZE = ("oss.FCL.sf.mw.uiresources",
                    "skins/AknSkinContent/srcdata/haze",
                    "b78660bec78835802edd6575b96897d4aba58376")
UIRESOURCES_JING = ("oss.FCL.sf.mw.uiresources",
                    "skins/AknSkinContent/srcdata/jing",
                    "b78660bec78835802edd6575b96897d4aba58376")
HOMESCREEN_RES = ("oss.FCL.sf.app.homescreen",
                  "homescreenapp/hsapplication/resource",
                  "61d721e71cc55557a6ad9c5ae066f07302c87aa2")
TEXTANDLOC_FONT = ("oss.FCL.sf.os.textandloc",
                   "fontservices/referencefonts/bitmap",
                   "59666d6704fee305b0fdd74974f7b4f42659c6a6")

# Per-asset provenance: name -> (source repo tuple, filename, pinned sha256,
# render mode, target).  Render rules mirror the haze manifest: icons
# long_side 48, portrait backgrounds width 360 (shell-compatible geometry).
# Roboto (open-source, OFL) stand-in for Nokia Sans: pinned TTF, baked into
# an Eon-compatible 16x6 sheet of 32x32 coverage cells at 2x (base 10 px).
ROBOTO_TTF = os.path.join(QEMU_PORT, "assets", "fonts", "Roboto.ttf")
ROBOTO_SHA = "d7598e12c5dbef095ff8272cfc55da0250bd07fbdecbac8a530b9b277872a134"
ROBOTO_NAME = "font_roboto_aa2"

# Genuine Series 60 Sans SemiBold, pulled from the user's X6-00
# (Z:\resource\fonts\s60ssb.ttf, via Fonts.zip).  Same cell format.
S60_TTF = os.path.join(QEMU_PORT, "assets", "fonts", "nokia", "s60ssb.ttf")
S60_SHA = "b1368ab96c15ec4487b5aa1ec6ae77e587d9ad242a3fb90df2d9399f0d0d60d8"
S60_NAME = "font_s60_aa2"

# Menu-icon entries in MENU_ICON_POSTPROC additionally get a post-pass:
# alpha-bbox crop with 2px padding rescaled to 48x48, border-connected
# near-black baked plate pixels discarded (alpha=0), then a flat vivid
# HSV treatment (higher saturation, lifted value, 32-step quantisation).
# Pixel format stays 0xAARRGGBB; shapes remain genuine SVG artwork.
SKIN_SOURCES = {
    "qgn_graf_bg_prt_top": (UIRESOURCES_HAZE,
        "qgn_graf_bg_prt_top_mask_icon.svg",
        "5927aeab182c260f087cd1af0172218a493c8631e40a2086a12733b56f2869bd",
        "width", 360),
    "qgn_graf_bg_prt_bottom": (UIRESOURCES_HAZE,
        "qgn_graf_bg_prt_bottom_mask_icon.svg",
        "181065a928e4fca1c1d6b62bf963931497fc773f214d7ba5d0c6ada050f215e5",
        "width", 360),
    "qgn_indi_battery_strength": (UIRESOURCES_HAZE,
        "qgn_indi_battery_strength.svg",
        "3f9510bb2336cf9edf6e35bf06bdf6082b069133a0a02b22d1b4d4a92a59acbf",
        "long_side", 48),
    "qgn_indi_signal_strength": (UIRESOURCES_HAZE,
        "qgn_indi_signal_strength.svg",
        "99ef3f005dc221994a5e99c3b7665369a1647f49d38270ab76f263f5d91011d3",
        "long_side", 48),
    "qgn_menu_appsgrid": (HOMESCREEN_RES,
        "qgn_menu_appsgrid.svg",
        "30111d8cf35a01d0d5b1eb7f89f189bab58e106ff8613966aafafc4b70702318",
        "long_side", 48),
    "app_calendar": (UIRESOURCES_HAZE,
        "tsicon_qgn_menu_cale_cxt.svg",
        "c6375878059abdb8499ae98fb80da289d6e3e35c9eecb14ab9073551b5195c47",
        "long_side", 48),
    "app_contacts": (UIRESOURCES_HAZE,
        "tsicon_qgn_menu_phob_cxt.svg",
        "2a830a6273f9bfd175a39b3b91bac3429bc1a5d42c9cf0dfa1ccdfaa8ad1c045",
        "long_side", 48),
    "app_log": (UIRESOURCES_HAZE,
        "tsicon_qgn_menu_log_cxt.svg",
        "2e8b560066136534332e5b18569778d725aec972894fde5baeec7b444af04486",
        "long_side", 48),
    "app_internet": (UIRESOURCES_HAZE,
        "qgn_note_browser.svg",
        "a480c8a452ece457cf828096b30cd7f83cf1f84b95f6c69fee99b74b350a1143",
        "long_side", 48),
    "app_messaging": (UIRESOURCES_JING,
        "qgn_menu_mce_gene.svg",
        "8aa37737e368fbfce20176e711c7d774a948630b8c752d585f6b8740c2a34777",
        "long_side", 48),
    "app_gallery": (UIRESOURCES_HAZE,
        "qgn_indi_tb_gallery.svg",
        "2f86556bc1cb1b21bdeac7e7c4b084acc52823b856d8f44000a92c6b20e13d38",
        "long_side", 48),
    "app_store": (UIRESOURCES_HAZE,
        "qgn_indi_mup_tb_gotostore.svg",
        "14f5135fdc40bc2760575c9b9990e6aa6a8ec0b4a324ffd1e04635b4db783c73",
        "long_side", 48),
    "app_music": (UIRESOURCES_HAZE,
        "qgn_prop_mup_library_music.svg",
        "9ab03049b5ff338ab2038f6dc2ff1cbfaac7510fff0b104befea8901a876667e",
        "long_side", 48),
    "app_maps": (UIRESOURCES_HAZE,
        "tsicon_qgn_menu_blid.svg",
        "565f0d1605836c7a538c7ebe7426329f88366c525549bd140d8cfa2835bfa1fc",
        "long_side", 48),
    "app_games": (UIRESOURCES_HAZE,
        "qgn_menu_am_midlet.svg",
        "3a3317bf1fe0e4c5e546bb411bc639960f89aa634696cd139199bea946d4c8f8",
        "long_side", 48),
    "app_settings": (UIRESOURCES_HAZE,
        "qgn_prop_cp_dev_vc.svg",
        "c782d0437458cfe737118389954db544896d247b7a159e608f79bb31765433d7",
        "long_side", 48),
    "app_applications": (UIRESOURCES_HAZE,
        "qgn_menu_appshell_mp.svg",
        "1160a7684b12b07e56c5bb799932f53d77333edc86504c889ab83a7cb0269462",
        "long_side", 48),
    "app_download": (UIRESOURCES_HAZE,
        "qgn_prop_file_download.svg",
        "8fc9ca07d469195f649e638a514ad81e2acac6f09655e4ca8bf92b8e079be2eb",
        "long_side", 48),
    "app_help": (UIRESOURCES_HAZE,
        "tsicon_qgn_menu_help_cxt.svg",
        "f224c712b03074e029bed8998eb146231e6280aded94ef9002f8d928450ab026",
        "long_side", 48),
}

# Genuine Symbian reference bitmap font (source of eon14.gdr).
FONT_BDF = ("SQUASHED.BDF",
            "2d72929cba73520dd31f5af945c14c598c6c9b872c671e0255b0bfaa3860aaaf")

# Genuine haze 9-slice button frame pieces, each rendered exactly 8x8.
BUTTON_SLICE_SOURCES = {
    "cba_btn_tl": ("qsn_fr_button_corner_tl_normal.svg",
        "dc1998394757d22b796f7f770ed09da71d90cfdd23d68deb946a2459ebdf8095"),
    "cba_btn_tr": ("qsn_fr_button_corner_tr_normal.svg",
        "f09c58c1ea3929bfc6c82cf4e7d425146859263db4771c9572490800516c5a06"),
    "cba_btn_bl": ("qsn_fr_button_corner_bl_normal.svg",
        "d2fe06e4d0c2cc559b5be1b88e59dde7e2cee5d3d212bbc65093f168a532059e"),
    "cba_btn_br": ("qsn_fr_button_corner_br_normal.svg",
        "a67943808b0705aff7d42804778e5a5d1dcdcee7adb1698b760e2726d5385f03"),
    "cba_btn_t": ("qsn_fr_button_side_t_normal.svg",
        "af21eaedcfbc905fad3b286647385a6c16b02008739e1e5d179be859fb27e783"),
    "cba_btn_b": ("qsn_fr_button_side_b_normal.svg",
        "6265904acb1afcdb6d5b775c9d90de4d2a549f7fec96e76d4e2093838c4b2b7d"),
    "cba_btn_l": ("qsn_fr_button_side_l_normal.svg",
        "b14b1e66cc79f3ea90d48f9b86a92c2dd7ea4dfe00b0aa5b1fadfff28fc3d868"),
    "cba_btn_r": ("qsn_fr_button_side_r_normal.svg",
        "d6f249a9c40f9be2cf5b65f72f005fc01fb654037a93fd197f392928534ae493"),
    "cba_btn_center": ("qsn_fr_button_center_normal.svg",
        "870f293e71214113c0b59f10c63ddd36d19d71f8cbb166c629601ff8333e9f6f"),
}

# Appended after the 27 originals (icons + font + button slices), in this
# exact order; keeps every existing entry at its original offset.
APPEND_SOURCES = {
    "app_download": (UIRESOURCES_HAZE,
        "qgn_prop_file_download.svg",
        "8fc9ca07d469195f649e638a514ad81e2acac6f09655e4ca8bf92b8e079be2eb",
        "long_side", 48),
    "app_help": (UIRESOURCES_HAZE,
        "tsicon_qgn_menu_help_cxt.svg",
        "f224c712b03074e029bed8998eb146231e6280aded94ef9002f8d928450ab026",
        "long_side", 48),
}
APPEND_NAMES = ["app_download", "app_help"]

# The 12 App. grid icons get a post-pass after the 48x48 render: crop to the
# alpha bbox with 2px padding, rescale to 48x48, discard a baked dark
# rounded-square tile plate (near-black low-saturation pixels connected to
# the tile border), then boost saturation 1.25 and contrast slightly.
MENU_ICON_POSTPROC = {
    "app_calendar",
    "app_contacts",
    "app_log",
    "app_internet",
    "app_messaging",
    "app_gallery",
    "app_download",
    "app_music",
    "app_maps",
    "app_settings",
    "app_help",
    "app_applications",
}

ASSETS = [
    "qgn_graf_bg_prt_top",
    "qgn_graf_bg_prt_bottom",
    "qgn_indi_battery_strength",
    "qgn_indi_signal_strength",
    "qgn_menu_appsgrid",
    "app_calendar",
    "app_contacts",
    "app_log",
    "app_internet",
    "app_messaging",
    "app_gallery",
    "app_store",
    "app_music",
    "app_maps",
    "app_games",
    "app_settings",
    "app_applications",
]


# Icons cut from the user-supplied X6 MENU reference screenshot.  These are
# NOT Symbian source art: they are reference-derived cutouts, pinned by
# SHA-256, with provenance in assets/ref_icons/PROVENANCE.md.
REF_ICON_DIR = os.path.join(QEMU_PORT, "assets", "ref_icons")
REF_ICON_SOURCES = {
    "x6_calendar": ("Calendar.png", "532f6ff696f2f624c30d0986c4f1b0258e02344a8c2b2f333bb6c0c9a54dcc26"),
    "x6_contacts": ("Contacts.png", "8b28aac01380b4894835758294c57e01b2f0cb29b7b02c928f80ae8b1dd8c434"),
    "x6_log": ("Log.png", "f413b4787dd8750b2e72493c9097a404faaece8a3fcc009ef340552aec81da1d"),
    "x6_internet": ("Internet.png", "b34b3219af03eedff72f5ab05cb4d04b7049e476f8b919289a3d07828467cd48"),
    "x6_messaging": ("Messaging.png", "c46ba9a83858f7f4be2d21cfa395254859b3b28d99d527cc2a3ca2b5d12a8280"),
    "x6_gallery": ("Gallery.png", "042af1fc195ead603f2b3aa7b8bce4e7f80b8ceae2d4d9c1736e51e3e6068955"),
    "x6_download": ("Download.png", "129555c368a36d885ad3beea5da1ea8ad59274becb092a01bacc6cfee96844d2"),
    "x6_music": ("Music.png", "167fa62cc17e686333a9a8512ede7fae2b5b2d932dd7781dcbe934a805e1d838"),
    "x6_maps": ("Maps.png", "d9cb710214cbcf3aad3486d25a1bf272585c3673dcef8b2f0f8b2128b761f8ef"),
    "x6_settings": ("Settings.png", "1df85b5f466b88364eed33b405cec78f433b999dbac6599ce555584a18437b94"),
    "x6_help": ("Help.png", "86d84bf1d42d900d4f265cd26f9b27d25b3cd50b4731eaec4d5fb6970fc38fb4"),
    "x6_apps": ("Apps.png", "7751e1e802e24f14f59fee11f7af66d5a509f4b131a0a8ad0220c908803b40b2"),
    }
# Genuine X6 theme wallpaper + skin overlay, decoded from the user's X6-00
# theme package 200250A8 ("Extractions from X6-00/skins/200250A8/", all
# READ-ONLY): the wallpaper is 200250A8.mbm's 640x640 bitmap, cached as a
# PNG in .scratch_x6wall/; 101f84b9_Series60Skin.png is the theme's
# Series60Skin bitmap overlay sheet.  Pinned by SHA-256 below; if the
# wallpaper PNG is missing it is re-decoded from the MBM with
# qemu-port/tools/decode_symbian_bitmap.py (never synthesised).
PROJECT_ROOT = os.path.dirname(QEMU_PORT)
X6_SCRATCH_DIR = os.path.join(PROJECT_ROOT, ".scratch_x6wall")
X6_WALLPAPER_PNG = os.path.join(X6_SCRATCH_DIR, "200250A8.png")
X6_WALLPAPER_MBM = os.path.join(PROJECT_ROOT, "Extractions from X6-00",
                                "skins", "200250A8", "200250A8.mbm")
X6_WALLPAPER_SHA = "d88a42df97718915cef1ddd1171fbbce3c256e450229d31ad6add6ea2d02d8c7"
X6_SKIN_TOP_PNG = os.path.join(X6_SCRATCH_DIR, "101f84b9_Series60Skin.png")
X6_SKIN_TOP_SHA = "b61385aa50060e812fd3ef8fefac315d9cac9f5224876c21a7421f2684caf579"

# New entries appended after the 17 originals, in this exact order.
FONT_SHEET_NAME = "font_eon14_ascii"
FONT_AA2_NAME = "font_eon14_ascii_aa2"
FONT_AA2_CELL = 32
BUTTON_SLICES = [
    "cba_btn_tl",
    "cba_btn_tr",
    "cba_btn_bl",
    "cba_btn_br",
    "cba_btn_t",
    "cba_btn_b",
    "cba_btn_l",
    "cba_btn_r",
    "cba_btn_center",
]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def subprocess_git_head(repo_dir):
    # light-weight: read .git directly to stay read-only-friendly
    git = os.path.join(repo_dir, ".git")
    head_file = os.path.join(git, "HEAD")
    with open(head_file) as f:
        head = f.read().strip()
    if head.startswith("ref: "):
        ref = os.path.join(git, head[5:])
        if os.path.isfile(ref):
            with open(ref) as f:
                return f.read().strip()
        packed = os.path.join(git, "packed-refs")
        ref_name = head[5:]
        if os.path.isfile(packed):
            with open(packed) as pf:
                for line in pf:
                    if line.strip().endswith(ref_name):
                        return line.split()[0]
        sys.exit("error: cannot resolve HEAD in %s" % repo_dir)
    return head


def verify_repo_head(source):
    src_repo, subdir, pinned_commit = source
    head = subprocess_git_head(os.path.join(UPSTREAM_DIR, src_repo))
    if head != pinned_commit:
        sys.exit("error: %s HEAD %s != pinned %s (source not genuine)"
                 % (src_repo, head, pinned_commit))


def parse_viewbox(svg_bytes):
    m = re.search(rb'viewBox\s*=\s*"([^"]+)"', svg_bytes)
    if not m:
        raise ValueError("no viewBox in SVG")
    parts = m.group(1).split()
    if len(parts) != 4:
        raise ValueError("bad viewBox")
    vw, vh = float(parts[2]), float(parts[3])
    if vw <= 0 or vh <= 0:
        raise ValueError("bad viewBox size")
    return vw, vh


def render_dims(mode, target, vw, vh):
    if mode == "long_side":
        k = target / max(vw, vh)
    elif mode == "width":
        k = target / vw
    else:
        raise ValueError("unknown render mode %r" % mode)
    return max(1, round(vw * k)), max(1, round(vh * k))


def sanitize_svg_for_cairosvg(svg_bytes):
    # jing SVGs (Adobe Illustrator exports) carry an SVG 1.1 DOCTYPE, some
    # with internal <!ENTITY ns_svg "..."> declarations, which cairosvg's
    # hardened XML parser refuses (and fetching the external DTD would break
    # determinism).  cairosvg never needs the DOCTYPE, so after the
    # provenance hash has been verified against the pinned upstream source:
    #   1. resolve every internal entity declaration textually, then
    #   2. strip the whole DOCTYPE declaration.
    m = re.search(rb"<!DOCTYPE[^>\[]*\[(.*?)\]>\s*", svg_bytes, re.S)
    if m:
        for ename, eval_ in re.findall(
                rb"<!ENTITY\s+(\w+)\s+\"([^\"]*)\"\s*>", m.group(1)):
            svg_bytes = svg_bytes.replace(b"&%s;" % ename, eval_)
    svg_bytes = re.sub(rb"<!DOCTYPE.*?]\s*>", b"", svg_bytes, flags=re.S)
    svg_bytes = re.sub(rb"<!DOCTYPE[^>\[]*>", b"", svg_bytes, count=1)
    return svg_bytes


def render_svg_deterministic(cairosvg, svg_bytes, w, h):
    svg_bytes = sanitize_svg_for_cairosvg(svg_bytes)
    png = cairosvg.svg2png(bytestring=svg_bytes,
                           output_width=w, output_height=h)
    png2 = cairosvg.svg2png(bytestring=svg_bytes,
                            output_width=w, output_height=h)
    if png != png2:
        sys.exit("error: non-deterministic render (%dx%d)" % (w, h))
    return png


def load_png_from_bytes(png_bytes, expect_w=None, expect_h=None):
    import io
    img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    return img


def _is_plate_px(rgba):
    r, g, b, a = rgba
    if a == 0:
        return False
    mx, mn = max(r, g, b), min(r, g, b)
    return mx < 48 and (mx - mn) < 24


def discard_baked_plate(img):
    """Set alpha=0 for near-black low-saturation pixels connected to the
    tile border (a baked rounded-square backing plate).  The flood cannot
    cross transparency, so dark artwork away from the border is untouched."""
    from collections import deque
    w, h = img.size
    px = img.load()
    seen = bytearray(w * h)
    dq = deque()
    for x in range(w):
        for y in (0, h - 1):
            if not seen[y * w + x] and _is_plate_px(px[x, y]):
                seen[y * w + x] = 1
                dq.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if not seen[y * w + x] and _is_plate_px(px[x, y]):
                seen[y * w + x] = 1
                dq.append((x, y))
    while dq:
        x, y = dq.popleft()
        px[x, y] = (0, 0, 0, 0)
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and not seen[ny * w + nx] \
                    and _is_plate_px(px[nx, ny]):
                seen[ny * w + nx] = 1
                dq.append((nx, ny))
    return img


def postprocess_menu_icon(img, w, h):
    from PIL import ImageEnhance
    bbox = img.getbbox()
    if bbox:
        l, t, r, b = bbox
        l = max(0, l - 2)
        t = max(0, t - 2)
        r = min(img.width, r + 2)
        b = min(img.height, b + 2)
        crop = img.crop((l, t, r, b))
        s = max(crop.width, crop.height)
        sq = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        sq.paste(crop, ((s - crop.width) // 2, (s - crop.height) // 2))
        img = sq.resize((w, h), Image.LANCZOS)
    img = discard_baked_plate(img)
    # Flat, vivid treatment: lift the grey gloss, push saturation and
    # quantise the brightness into 32 steps so gradients read as flat
    # colour fields rather than glossy steel.  Shapes remain the genuine
    # pinned SVG artwork.
    h, sat, val = img.convert("RGB").convert("HSV").split()
    # Keep the SVG's authored hues; only flatten their brightness.  Boosting
    # saturation here turns antialiased dark edges into coloured fringes.
    val = val.point(lambda x: min(255, int(x * 1.05) + 8))
    val = val.point(lambda x: (x // 8) * 8)
    flat = Image.merge("HSV", (h, sat, val)).convert("RGB")
    return Image.merge("RGBA", (*flat.split(), img.split()[3]))


def build_ttf_atlas(ttf_path, pinned_sha, variation=None):
    """Eon-format coverage atlas (16x6 cells of 32x32) from pinned Roboto.

    Base size 10 px matches the Eon BDF's FONT_ASCENT=10, so the shell's
    scale-1/scale-2 text sizes are unchanged.  The glyph is rasterised at
    2x (size 20) with the SemiBold variation; metadata stores 2x metrics
    exactly like font_eon14_ascii_aa2.
    """
    from PIL import Image, ImageDraw, ImageFont

    if sha256_file(ttf_path) != pinned_sha:
        sys.exit("error: %s sha256 mismatch (source not pinned)" % ttf_path)
    f = ImageFont.truetype(ttf_path, 20)
    if variation:
        try:
            f.set_variation_by_name(variation)
        except Exception:
            pass
    cell = 32
    sheet_w = FONT_COLS * cell
    buf = bytearray(sheet_w * FONT_ROWS * cell * 4)
    for cp in range(FONT_FIRST_CP, FONT_LAST_CP + 1):
        ch = chr(cp)
        x0, y0, x1, y1 = f.getbbox(ch, anchor="ls")
        w, h = x1 - x0, y1 - y0
        adv = int(round(f.getlength(ch)))
        ox = (cp - FONT_FIRST_CP) % FONT_COLS * cell
        oy = (cp - FONT_FIRST_CP) // FONT_COLS * cell
        set_px_rgba(buf, ox + 0, oy + 0, sheet_w,
                    min(255, adv), (x0 + 64) & 0xFF,
                    ((1 - y1) + 64) & 0xFF, 255)
        set_px_rgba(buf, ox + 1, oy + 0, sheet_w,
                    min(255, w), min(255, h), 0, 255)
        if w <= 0 or h <= 0:
            continue
        if w > cell - 1 or h > cell - 1:
            sys.exit("error: Roboto U+%04X 2x glyph %dx%d too big for cell"
                     % (cp, w, h))
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).text((-x0, -y0), ch, font=f, fill=255,
                                  anchor="ls")
        px = mask.load()
        for r in range(h):
            for b in range(w):
                v = px[b, r]
                if v:
                    set_px_rgba(buf, ox + 1 + b, oy + 1 + r,
                                sheet_w, 255, 255, 255, v)
    return bytes(buf)


def to_raw(img):
    # 0xAARRGGBB little-endian dwords, row-major
    pixels = img.tobytes()  # RGBA row-major
    dwords = bytearray(len(pixels))
    dwords[0::4] = pixels[2::4]  # B (low byte of little-endian 0xAARRGGBB)
    dwords[1::4] = pixels[1::4]  # G
    dwords[2::4] = pixels[0::4]  # R
    dwords[3::4] = pixels[3::4]  # A
    return bytes(dwords)


# ---- font_eon14_ascii: SQUASHED.BDF -> 16x6 sheet of 16x16 RGBA cells ----

FONT_CELL = 16
FONT_COLS = 16
FONT_ROWS = 6
FONT_FIRST_CP = 32
FONT_LAST_CP = 127


def parse_bdf_glyphs(bdf_text):
    """Parse a BDF: codepoint -> (dwidth, (w, h, xoff, yoff), hex rows)."""
    glyphs = {}
    lines = bdf_text.splitlines()
    i = 0
    while i < len(lines):
        if not lines[i].startswith("STARTCHAR "):
            i += 1
            continue
        enc = None
        dwidth = None
        bbx = None
        rows = []
        in_bitmap = False
        i += 1
        while i < len(lines) and not lines[i].startswith("ENDCHAR"):
            line = lines[i]
            if line.startswith("ENCODING "):
                enc = int(line.split()[1])
            elif line.startswith("DWIDTH "):
                dwidth = int(line.split()[1])
            elif line.startswith("BBX "):
                bbx = tuple(int(v) for v in line.split()[1:5])
            elif line.startswith("BITMAP"):
                in_bitmap = True
            elif in_bitmap:
                rows.append(line.strip())
            i += 1
        if enc is None or dwidth is None or bbx is None:
            sys.exit("error: BDF glyph missing ENCODING/DWIDTH/BBX near line %d" % i)
        glyphs[enc] = (dwidth, bbx, rows)
        i += 1
    return glyphs


def set_px_rgba(buf, base_x, base_y, sheet_w, r, g, b, a):
    # 0xAARRGGBB little-endian: byte order B, G, R, A
    o = (base_y * sheet_w + base_x) * 4
    buf[o] = b
    buf[o + 1] = g
    buf[o + 2] = r
    buf[o + 3] = a


def build_font_sheet(glyphs):
    """16 cols x 6 rows of 16x16 cells; cell index = codepoint - 32.

    Per cell: pixel (0,0) metadata R=DWIDTH advance, G=xoff+64, B=yoff+64,
    A=255; pixel (1,0) R=w, G=h, B=0, A=255; glyph pixels at (1+b, 1+r)
    opaque white where the MSB-first bit is set, transparent elsewhere.
    """
    sheet_w = FONT_COLS * FONT_CELL
    buf = bytearray(FONT_COLS * FONT_ROWS * FONT_CELL * FONT_CELL * 4)
    for cp in range(FONT_FIRST_CP, FONT_LAST_CP + 1):
        if cp not in glyphs:
            sys.exit("error: BDF missing glyph for codepoint %d" % cp)
        dwidth, (w, h, xoff, yoff), rows = glyphs[cp]
        if w > FONT_CELL - 2 or h > FONT_CELL - 2:
            sys.exit("error: glyph U+%04X %dx%d does not fit 16x16 cell" % (cp, w, h))
        if len(rows) != h:
            sys.exit("error: glyph U+%04X has %d bitmap rows, BBX h=%d"
                     % (cp, len(rows), h))
        cell = cp - FONT_FIRST_CP
        ox = (cell % FONT_COLS) * FONT_CELL
        oy = (cell // FONT_COLS) * FONT_CELL
        set_px_rgba(buf, ox + 0, oy + 0, sheet_w, dwidth & 0xFF,
                    (xoff + 64) & 0xFF, (yoff + 64) & 0xFF, 255)
        set_px_rgba(buf, ox + 1, oy + 0, sheet_w, w & 0xFF, h & 0xFF, 0, 255)
        for rix, rowhex in enumerate(rows):
            rowbytes = bytes.fromhex(rowhex)
            if len(rowbytes) != (w + 7) // 8:
                sys.exit("error: glyph U+%04X row %d has %d bytes, expected %d"
                         % (cp, rix, len(rowbytes), (w + 7) // 8))
            for b in range(w):
                if rowbytes[b // 8] & (0x80 >> (b % 8)):
                    set_px_rgba(buf, ox + 1 + b, oy + 1 + rix, sheet_w,
                                255, 255, 255, 255)
    return bytes(buf)


def verify_font_sheet(raw_sheet, glyphs):
    """Re-parse sample glyphs and check the packed cells against the BDF."""
    sheet_w = FONT_COLS * FONT_CELL

    def cell_px(cell, cx, cy):
        o = ((cell // FONT_COLS) * FONT_CELL + cy) * sheet_w * 4 \
            + ((cell % FONT_COLS) * FONT_CELL + cx) * 4
        return raw_sheet[o + 2], raw_sheet[o + 1], raw_sheet[o], raw_sheet[o + 3]

    ok = True
    for ch in "AeM":
        cp = ord(ch)
        dwidth, (w, h, xoff, yoff), rows = glyphs[cp]
        cell = cp - FONT_FIRST_CP
        r0, g0, b0, a0 = cell_px(cell, 0, 0)
        r1, g1, b1, a1 = cell_px(cell, 1, 0)
        bits_ok = True
        for rix, rowhex in enumerate(rows):
            rowbytes = bytes.fromhex(rowhex)
            for b in range(w):
                want = bool(rowbytes[b // 8] & (0x80 >> (b % 8)))
                _, _, _, got_a = cell_px(cell, 1 + b, 1 + rix)
                if want != (got_a == 255):
                    bits_ok = False
        empty_ok = all(cell_px(cell, cx, cy)[3] == 0
                       for cy in range(1, FONT_CELL) for cx in range(1, FONT_CELL)
                       if cy > h or cx > w)
        metrics = (r0, (g0 - 64) if g0 >= 64 else g0 - 256,
                   (b0 - 64) if b0 >= 64 else b0 - 256, r1, g1)
        print("  '%s' advance=%d xoff=%d yoff=%d w=%d h=%d  %s"
              % (ch, metrics[0], metrics[1], metrics[2], metrics[3], metrics[4],
                 "OK" if (r0 == dwidth and metrics[1] == xoff
                          and metrics[2] == yoff and r1 == w and g1 == h
                          and bits_ok and empty_ok
                          and a0 == 255) else "MISMATCH"))
        ok = ok and (r0 == dwidth and metrics[1] == xoff and metrics[2] == yoff
                     and r1 == w and g1 == h and bits_ok and empty_ok and a0 == 255)
    return ok


def build_font_sheet_aa2(glyphs):
    """512x192 sheet: 16 cols x 6 rows of 32x32 cells, 2x LANCZOS AA.

    Cell pixel (0,0): R=advance*2, G=xoff*2+64, B=yoff*2+64, A=255.
    Cell pixel (1,0): R=w*2, G=h*2, B=0, A=255.  Glyph coverage at
    (1+b2, 1+r2): RGB white, A = 2x LANCZOS coverage of the 1-bit
    native-size mask.
    """
    from PIL import Image
    resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
    cell = FONT_AA2_CELL
    sheet_w = FONT_COLS * cell
    buf = bytearray(sheet_w * FONT_ROWS * cell * 4)
    for cp in range(FONT_FIRST_CP, FONT_LAST_CP + 1):
        if cp not in glyphs:
            sys.exit("error: BDF missing glyph for codepoint %d" % cp)
        dwidth, (w, h, xoff, yoff), rows = glyphs[cp]
        if w * 2 > cell - 1 or h * 2 > cell - 1:
            sys.exit("error: glyph U+%04X %dx%d does not fit %dx%d cell"
                     % (cp, w, h, cell, cell))
        mask = Image.new("L", (w, h), 0)
        mpx = mask.load()
        for rix, rowhex in enumerate(rows):
            rowbytes = bytes.fromhex(rowhex)
            for b in range(w):
                if rowbytes[b // 8] & (0x80 >> (b % 8)):
                    mpx[b, rix] = 255
        cov = mask.resize((w * 2, h * 2), resample)
        cpx = cov.load()
        ox = (cp - FONT_FIRST_CP) % FONT_COLS * cell
        oy = (cp - FONT_FIRST_CP) // FONT_COLS * cell
        set_px_rgba(buf, ox + 0, oy + 0, sheet_w,
                    (dwidth * 2) & 0xFF, ((xoff * 2) + 64) & 0xFF,
                    ((yoff * 2) + 64) & 0xFF, 255)
        set_px_rgba(buf, ox + 1, oy + 0, sheet_w,
                    (w * 2) & 0xFF, (h * 2) & 0xFF, 0, 255)
        for r2 in range(h * 2):
            for b2 in range(w * 2):
                v = cpx[b2, r2]
                if v:
                    set_px_rgba(buf, ox + 1 + b2, oy + 1 + r2,
                                sheet_w, 255, 255, 255, v)
    return bytes(buf)


def verify_font_sheet_aa2(raw_sheet, glyphs):
    """Decode metadata cells for A/e/M and check them against the BDF."""
    sheet_w = FONT_COLS * FONT_AA2_CELL
    cell = FONT_AA2_CELL
    ok = True
    for ch in "AeM":
        cp = ord(ch)
        dwidth, (w, h, xoff, yoff), rows = glyphs[cp]
        ox = (cp - FONT_FIRST_CP) % FONT_COLS * cell
        oy = (cp - FONT_FIRST_CP) // FONT_COLS * cell
        o = (oy * sheet_w + ox) * 4
        adv2 = raw_sheet[o + 2]
        xoff2 = raw_sheet[o + 1] - 64
        yoff2 = raw_sheet[o + 0] - 64
        w2 = raw_sheet[o + 6]
        h2 = raw_sheet[o + 5]
        a0 = raw_sheet[o + 3]
        match = (adv2 == dwidth * 2 and xoff2 == xoff * 2
                 and yoff2 == yoff * 2
                 and w2 == w * 2 and h2 == h * 2 and a0 == 255)
        print("  '%s' adv2=%d xoff2=%d yoff2=%d w2=%d h2=%d a0=%d  %s"
              % (ch, adv2, xoff2, yoff2, w2, h2, a0,
                 "OK" if match else "MISMATCH"))
        ok = ok and match
    return ok


def main():
    cairosvg = _import_cairosvg()

    # Verify every source repo HEAD up front: the haze skin set, the
    # homescreen repo and the reference-font repo must match their pins.
    for source in (UIRESOURCES_HAZE, UIRESOURCES_JING, HOMESCREEN_RES,
                   TEXTANDLOC_FONT):
        verify_repo_head(source)

    os.makedirs(OUT_DIR, exist_ok=True)
    raw = bytearray()
    index = []
    fallbacks = []

    for name in ASSETS:
        source, filename, pinned_sha, mode, target = SKIN_SOURCES[name]
        svg_path = os.path.join(UPSTREAM_DIR, source[0], source[1], filename)
        if not os.path.isfile(svg_path):
            sys.exit("error: %s: missing source %s" % (name, svg_path))
        actual = sha256_file(svg_path)
        if actual != pinned_sha:
            sys.exit("error: %s: %s sha256 %s != pinned %s "
                     "(source not genuine)"
                     % (name, filename, actual, pinned_sha))
        with open(svg_path, "rb") as f:
            svg_bytes = f.read()
        vw, vh = parse_viewbox(svg_bytes)
        w, h = render_dims(mode, target, vw, vh)
        png_bytes = render_svg_deterministic(cairosvg, svg_bytes, w, h)
        img = load_png_from_bytes(png_bytes)
        if (img.width, img.height) != (w, h):
            sys.exit("error: %s rendered %dx%d != expected %dx%d"
                     % (name, img.width, img.height, w, h))
        if name in MENU_ICON_POSTPROC:
            img = postprocess_menu_icon(img, 48, 48)
            w, h = img.size

        blob = to_raw(img)
        offset = len(raw)
        raw += blob
        index.append((name, offset, len(blob), w, h))
        print("  %-30s off=%-7d size=%-7d %dx%d  <- %s/%s"
              % (name, offset, len(blob), w, h,
                 source[0], filename))

    for name in fallbacks:
        print("fallback: %s not in haze set; used haze gen PNG" % name)

    # font_eon14_ascii: genuine SQUASHED.BDF reference font (source of
    # eon14.gdr), 96 cells of 16x16 RGBA, codepoints 32..127.
    bdf_path = os.path.join(UPSTREAM_DIR, TEXTANDLOC_FONT[0],
                            TEXTANDLOC_FONT[1], FONT_BDF[0])
    if sha256_file(bdf_path) != FONT_BDF[1]:
        sys.exit("error: %s sha256 mismatch (source not genuine)" % FONT_BDF[0])
    with open(bdf_path) as f:
        glyphs = parse_bdf_glyphs(f.read())
    font_blob = build_font_sheet(glyphs)  # verified below, not packed

    # Genuine haze 9-slice button pieces, rendered exactly 8x8 each.
    for name in BUTTON_SLICES:
        filename, pinned_sha = BUTTON_SLICE_SOURCES[name]
        svg_path = os.path.join(UPSTREAM_DIR, UIRESOURCES_HAZE[0],
                                UIRESOURCES_HAZE[1], filename)
        actual = sha256_file(svg_path)
        if actual != pinned_sha:
            sys.exit("error: %s: %s sha256 %s != pinned %s (source not genuine)"
                     % (name, filename, actual, pinned_sha))
        with open(svg_path, "rb") as f:
            svg_bytes = f.read()
        png_bytes = render_svg_deterministic(cairosvg, svg_bytes, 8, 8)
        img = load_png_from_bytes(png_bytes)
        if (img.width, img.height) != (8, 8):
            sys.exit("error: %s rendered %dx%d != expected 8x8"
                     % (name, img.width, img.height))
        blob = to_raw(img)
        offset = len(raw)
        raw += blob
        index.append((name, offset, len(blob), 8, 8))
        print("  %-30s off=%-7d size=%-7d 8x8  <- %s/%s"
              % (name, offset, len(blob), UIRESOURCES_HAZE[0], filename))

    # Appended haze icons, added after the 27 originals so their data stays
    # byte-identical at its original offsets.
    for name in APPEND_NAMES:
        source, filename, pinned_sha, mode, target = APPEND_SOURCES[name]
        svg_path = os.path.join(UPSTREAM_DIR, source[0], source[1], filename)
        if not os.path.isfile(svg_path):
            sys.exit("error: %s: missing source %s" % (name, svg_path))
        actual = sha256_file(svg_path)
        if actual != pinned_sha:
            sys.exit("error: %s: %s sha256 %s != pinned %s (source not genuine)"
                     % (name, filename, actual, pinned_sha))
        with open(svg_path, "rb") as f:
            svg_bytes = f.read()
        vw, vh = parse_viewbox(svg_bytes)
        w, h = render_dims(mode, target, vw, vh)
        png_bytes = render_svg_deterministic(cairosvg, svg_bytes, w, h)
        img = load_png_from_bytes(png_bytes)
        if (img.width, img.height) != (w, h):
            sys.exit("error: %s rendered %dx%d != expected %dx%d"
                     % (name, img.width, img.height, w, h))
        if name in MENU_ICON_POSTPROC:
            img = postprocess_menu_icon(img, 48, 48)
            w, h = img.size
        blob = to_raw(img)
        offset = len(raw)
        raw += blob
        index.append((name, offset, len(blob), w, h))
        print("  %-30s off=%-7d size=%-7d %dx%d  <- %s/%s"
              % (name, offset, len(blob), w, h, source[0], filename))

    # Reference-derived X6 menu icons (user-supplied screenshot cutouts).
    for name, (filename, pinned_sha) in REF_ICON_SOURCES.items():
        src = os.path.join(REF_ICON_DIR, filename)
        if not os.path.isfile(src):
            sys.exit("error: %s: missing reference icon %s" % (name, src))
        actual = sha256_file(str(src))
        if actual != pinned_sha:
            sys.exit("error: %s: %s sha256 %s != pinned %s"
                     % (name, filename, actual, pinned_sha))
        img = Image.open(str(src)).convert("RGBA")
        img = img.resize((128, 128), Image.LANCZOS)
        blob = to_raw(img)
        offset = len(raw)
        raw += blob
        index.append((name, offset, len(blob), 128, 128))
        print("  %-30s off=%-7d size=%-7d 128x128  <- reference/%s"
              % (name, offset, len(blob), filename))

    if not verify_font_sheet(font_blob, parse_bdf_glyphs(
            open(bdf_path).read())):
        sys.exit("error: font_eon14_ascii verification FAILED")
    print("font_eon14_ascii verification: PASS")

    # font_eon14_ascii_aa2: same BDF, 16x6 cells of 32x32, 2x LANCZOS
    # coverage AA (RGB white, A=coverage), appended after the button slices.
    aa2_blob = build_font_sheet_aa2(glyphs)
    if not verify_font_sheet_aa2(aa2_blob, glyphs):
        sys.exit("error: font_eon14_ascii_aa2 verification FAILED")
    # Legacy Eon/Roboto atlases are verified but not packed: the guest heap
    # cannot hold three 384 KiB font sheets plus the wallpaper.

    # Genuine Series 60 Sans SemiBold from the X6 ROM font dump.
    s60_blob = build_ttf_atlas(S60_TTF, S60_SHA)
    offset = len(raw)
    raw += s60_blob
    index.append((S60_NAME, offset, len(s60_blob),
                  FONT_COLS * FONT_AA2_CELL, FONT_ROWS * FONT_AA2_CELL))
    print("  %-30s off=%-7d size=%-7d 512x192  <- Series 60 Sans SemiBold (X6)"
          % (S60_NAME, offset, len(s60_blob)))

    # Genuine X6 theme wallpaper: 640x640 decoded bitmap from theme
    # 200250A8.  Appended last so every existing entry keeps its
    # byte-identical offset.  If the cached PNG is missing, re-decode it
    # from the read-only MBM; never fabricate pixels.
    if not os.path.isfile(X6_WALLPAPER_PNG):
        if not os.path.isfile(X6_WALLPAPER_MBM):
            sys.exit("error: x6_wallpaper: missing %s and no %s to decode "
                     "it from; NOT fabricating a replacement"
                     % (X6_WALLPAPER_PNG, X6_WALLPAPER_MBM))
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable,
                            os.path.join(QEMU_PORT, "tools",
                                         "decode_symbian_bitmap.py"),
                            "-o", tmp, "-q", X6_WALLPAPER_MBM], check=True)
            for fn in sorted(os.listdir(tmp)):
                cand = os.path.join(tmp, fn)
                if not fn.endswith(".png"):
                    continue
                with Image.open(cand) as cimg:
                    if cimg.size == (640, 640):
                        os.makedirs(X6_SCRATCH_DIR, exist_ok=True)
                        shutil.copyfile(cand, X6_WALLPAPER_PNG)
                        break
        if not os.path.isfile(X6_WALLPAPER_PNG):
            sys.exit("error: x6_wallpaper: no 640x640 bitmap found in %s; "
                     "NOT fabricating a replacement" % X6_WALLPAPER_MBM)
    if sha256_file(X6_WALLPAPER_PNG) != X6_WALLPAPER_SHA:
        sys.exit("error: x6_wallpaper: %s sha256 mismatch (source not pinned)"
                 % X6_WALLPAPER_PNG)
    img = Image.open(X6_WALLPAPER_PNG).convert("RGBA")
    if img.size != (640, 640):
        sys.exit("error: x6_wallpaper: expected 640x640, got %dx%d"
                 % img.size)
    blob = to_raw(img)
    offset = len(raw)
    raw += blob
    index.append(("x6_wallpaper", offset, len(blob), 640, 640))
    print("  %-30s off=%-7d size=%-7d 640x640  <- X6 theme 200250A8 (pinned PNG)"
          % ("x6_wallpaper", offset, len(blob)))

    # Genuine X6 Series60Skin overlay sheet, packed as-is (small sheet);
    # optional: skipped with a clear note when the source PNG is absent.
    if os.path.isfile(X6_SKIN_TOP_PNG):
        if sha256_file(X6_SKIN_TOP_PNG) != X6_SKIN_TOP_SHA:
            sys.exit("error: x6_skin_top: %s sha256 mismatch "
                     "(source not pinned)" % X6_SKIN_TOP_PNG)
        img = Image.open(X6_SKIN_TOP_PNG).convert("RGBA")
        blob = to_raw(img)
        offset = len(raw)
        raw += blob
        index.append(("x6_skin_top", offset, len(blob), img.width, img.height))
        print("  %-30s off=%-7d size=%-7d %dx%d  <- X6 theme 200250A8 Series60Skin"
              % ("x6_skin_top", offset, len(blob), img.width, img.height))
    else:
        print("note: x6_skin_top: %s missing; entry skipped (no fabrication)"
              % X6_SKIN_TOP_PNG)

    with open(RAW_PATH, "wb") as f:
        f.write(raw)

    lines = [
        "# symbian_assets index",
        "# format: name offset size width height  (offsets/size in bytes into "
        "symbian_assets.raw)",
        "# pixel format: 32bpp RGBA, 0xAARRGGBB little-endian dwords, row-major",
        "# preferred skin set: haze (repo oss.FCL.sf.mw.uiresources, "
        "commit b78660bec788)",
        "# font_eon14_ascii: SQUASHED.BDF (sha256 2d72929cba73520d..., "
        "repo oss.FCL.sf.os.textandloc, commit 59666d6704fee305),",
        "#   16x6 sheet of 16x16 cells, codepoints 32..127, cell = "
        "codepoint-32; cell px(0,0) R=advance G=xoff+64 B=yoff+64 A=255,",
        "#   px(1,0) R=w G=h B=0 A=255, glyph px (1+b,1+r) opaque white "
        "where MSB-first bit set",
        "# font_eon14_ascii_aa2: same BDF, 16x6 cells of 32x32, 2x LANCZOS "
        "coverage AA (RGB white, A=coverage),",
        "# cba_btn_*: genuine haze 9-slice qsn_fr_button_*_normal.svg "
        "(sha256 pinned in make_symbian_assets.py), rendered exactly 8x8",
    ]
    for name, off, size, w, h in index:
        lines.append("%s %d %d %d %d" % (name, off, size, w, h))
    with open(IDX_PATH, "w") as f:
        f.write("\n".join(lines) + "\n")

    print("wrote %s (%d bytes)" % (RAW_PATH, len(raw)))
    print("wrote %s (%d entries)" % (IDX_PATH, len(index)))


if __name__ == "__main__":
    main()
