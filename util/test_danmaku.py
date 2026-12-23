"""Smoke-test an FFmpeg build with fontTools. Only --cuda needs an NVIDIA GPU."""

import argparse
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory

from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen


# Partial CUDA tiles and a moving, explicitly positioned glyph.
SOURCE = "color=gray:size=354x202:rate=20:duration=0.55,format=yuv420p"
TIMING = "settb=1/1000,setpts=PTS+17+floor(N/3)"
PTS = [17 + i * 50 + i // 3 for i in range(11)]
FILTER = "ass=test.ass:fontsdir=fonts"
ASS = r"""[Script Info]
ScriptType: v4.00+
PlayResX: 354
PlayResY: 202

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DanmakuTest,96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.05,0:00:00.60,Default,,0,0,0,,{\move(75,85,275,115)}😀
"""


def make_font(folder):
    # Two colored rectangles for U+1F600. No system font or platform fallback required.
    font = FontBuilder(1000, isTTF=True)
    glyphs = {}
    for name, left, right in [(".notdef", 0, 1000), ("emoji", 0, 1000),
                              ("red", 0, 500), ("blue", 500, 1000)]:
        pen = TTGlyphPen(None)
        pen.moveTo((left, 0))
        for point in [(left, 1000), (right, 1000), (right, 0)]:
            pen.lineTo(point)
        pen.closePath()
        glyphs[name] = pen.glyph()
    font.setupGlyphOrder(list(glyphs))
    font.setupCharacterMap({0x1F600: "emoji"})
    font.setupGlyf(glyphs)
    font.setupHorizontalMetrics({name: (1000, glyph.xMin) for name, glyph in glyphs.items()})
    font.setupHorizontalHeader(ascent=1000, descent=0)
    font.setupNameTable(dict(familyName="DanmakuTest", styleName="Regular",
                             fullName="DanmakuTest Regular", psName="DanmakuTest-Regular"))
    font.setupOS2(sTypoAscender=1000, sTypoDescender=0, usWinAscent=1000, usWinDescent=0)
    font.setupPost()
    font.font["CPAL"] = buildCPAL([[(1., 0., 0., 1.), (0., 0., 1., 1.)]])
    font.font["COLR"] = buildCOLR({"emoji": [("red", 0), ("blue", 1)]}, version=0)
    folder.mkdir()
    font.save(str(folder / "color.ttf"))


def check(exe, folder, target, cuda):
    def run(*args):
        return subprocess.check_output(
            [exe, "-nostdin", "-hide_banner", "-v", "error", *args], cwd=folder, timeout=60
        )

    x64 = (target in ("win64", "linux64") if target
           else platform.machine().lower() in ("amd64", "x86_64"))
    if target:
        config = run("-buildconf").split()
        arch = b"x86_64" if x64 else b"aarch64"
        system = b"mingw32" if target.startswith("win") else b"linux"
        if b"--arch=" + arch not in config or b"--target-os=" + system not in config:
            raise RuntimeError(f"Unexpected FFmpeg build configuration for {target}")
    if cuda and not x64:
        raise RuntimeError("--cuda requires an x86-64 build")
    if x64:
        if b"cuda" not in run("-h", "filter=ass").split():
            raise RuntimeError("Missing ass filter option cuda")
        if b"av1_nvenc" not in run("-encoders").split():
            raise RuntimeError("Missing av1_nvenc encoder")

    make_font(Path(folder, "fonts"))
    Path(folder, "test.ass").write_text(ASS, encoding="utf-8-sig")
    common = ["-f", "lavfi", "-i", SOURCE]
    output = ["-c:v", "rawvideo", "-threads:v", "1", "-fps_mode", "passthrough",
              "-enc_time_base:v", "1:1000"]

    # Gray input and a white ASS style can only produce chroma via the font palette.
    raw = run(*common, "-vf", FILTER, *output, "-f", "rawvideo", "-")
    luma = 354 * 202
    size = luma * 3 // 2
    if len(raw) != len(PTS) * size:
        raise RuntimeError("Unexpected number or size of rendered frames")
    for i in range(len(PTS)):
        chroma = raw[i * size + luma:(i + 1) * size]
        # Blue gives high U, red gives high V. Expect both from the second frame on.
        for plane in (chroma[:luma // 4], chroma[luma // 4:]):
            if (sum(c > 200 for c in plane) > 500) != (i > 0):
                raise RuntimeError(f"Unexpected COLR palette on frame {i}")

    def hashes(chain, *options):
        data = run(*options, *common, "-vf", f"{TIMING},{chain}", *output, "-f", "framehash", "-")
        rows = [line for line in data.splitlines() if line and not line.startswith(b"#")]
        pts = [int(row.split(b",")[2]) for row in rows]
        if pts != PTS:
            raise RuntimeError(f"{chain} produced unexpected timestamps {pts}")
        return rows

    reference = hashes(FILTER, "-cpuflags", "-avx2" if x64 else "0")
    if hashes(FILTER) != reference:
        raise RuntimeError("CPU output differs with optimizations disabled")
    if cuda:
        gpu = f"format=nv12,hwupload_cuda,{FILTER}:cuda=1,hwdownload,format=nv12,format=yuv420p"
        if hashes(gpu) != reference:
            raise RuntimeError("CUDA output differs from CPU output")
    print("PASS: COLR, CPU parity and timestamps"
          + (", CUDA and AV1 NVENC registration" if x64 else "")
          + (", CUDA NV12 parity" if cuda else ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ffmpeg", type=Path)
    parser.add_argument("--target", choices=["win64", "winarm64", "linux64", "linuxarm64"])
    parser.add_argument("--cuda", action="store_true", help="also run the CUDA kernel")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        check(args.ffmpeg.resolve(strict=True), tmp, args.target, args.cuda)
