"""Smoke-test a Windows FFmpeg build. Only --cuda needs an NVIDIA GPU."""

import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


# Odd number of frames, partial CUDA tiles and a moving, explicitly positioned glyph.
SOURCE = "color=gray:size=354x202:rate=20:duration=0.55,format=yuv420p"
TIMING = "settb=1/1000,setpts=PTS+17+floor(N/3)"
PTS = [17 + i * 50 + i // 3 for i in range(11)]
ASS = r"""[Script Info]
ScriptType: v4.00+
PlayResX: 354
PlayResY: 202

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Segoe UI Emoji,96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.05,0:00:00.60,Default,,0,0,0,,{\move(75,85,275,115)}😀
"""


def check(exe, folder, cuda):
    def run(*args):
        return subprocess.check_output(
            [exe, "-nostdin", "-hide_banner", "-v", "error", *args], cwd=folder, timeout=60
        )

    help_text = run("-h", "filter=ass")
    for option in (b"workers", b"cuda"):
        if option not in help_text.split():
            raise RuntimeError(f"Missing ass filter option {option.decode()}")
    if b"av1_nvenc" not in run("-encoders").split():
        raise RuntimeError("Missing av1_nvenc encoder")

    Path(folder, "test.ass").write_text(ASS, encoding="utf-8-sig")
    common = ["-filter_threads", "4", "-f", "lavfi", "-i", SOURCE]
    output = ["-c:v", "rawvideo", "-threads:v", "1", "-fps_mode", "passthrough",
              "-enc_time_base:v", "1:1000"]

    # Gray input and a white ASS style can only produce chroma via the font palette.
    raw = run(*common, "-vf", "ass=test.ass", *output, "-f", "rawvideo", "-")
    luma = 354 * 202
    size = luma * 3 // 2
    if len(raw) != len(PTS) * size:
        raise RuntimeError("Unexpected number or size of rendered frames")
    for i in range(len(PTS)):
        chroma = raw[i * size + luma:(i + 1) * size]
        colored = sum(abs(c - 128) > 20 for c in chroma) > 50
        if colored != (i > 0):
            raise RuntimeError(f"Unexpected emoji color on frame {i}. Check Segoe UI Emoji and COLR.")

    def hashes(chain, *options):
        data = run(*options, *common, "-vf", f"{TIMING},{chain}", *output, "-f", "framehash", "-")
        rows = [line for line in data.splitlines() if line and not line.startswith(b"#")]
        pts = [int(row.split(b",")[2]) for row in rows]
        if pts != PTS:
            raise RuntimeError(f"{chain} produced unexpected timestamps {pts}")
        return rows

    reference = hashes("ass=test.ass:workers=1", "-cpuflags", "-avx2")
    for workers in (1, 2, 4):
        chain = f"ass=test.ass:workers={workers}"
        if hashes(chain) != reference:
            raise RuntimeError(f"CPU output differs at workers={workers}")
        if cuda:
            gpu = f"format=nv12,hwupload_cuda,{chain}:cuda=1,hwdownload,format=nv12,format=yuv420p"
            if hashes(gpu) != reference:
                raise RuntimeError(f"CUDA output differs at workers={workers}")
    print("PASS: COLR, AV1 NVENC registration, ASS workers, CPU parity and timestamps"
          + (", CUDA NV12 parity" if cuda else ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ffmpeg", type=Path)
    parser.add_argument("--cuda", action="store_true", help="also run the CUDA kernel")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        check(args.ffmpeg.resolve(strict=True), tmp, args.cuda)
