# FFmpeg 弹幕压制版

本 fork 基于 [FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds)。手动工作流生成 **FFmpeg 9.1 GPL 静态版**，包含 ffmpeg、ffprobe 及对应平台的编解码器。

## 在 GitHub 上构建

打开 [Actions → Build FFmpeg](https://github.com/renmu123/FFmpeg-Builds/actions/workflows/build.yml)，点击 **Run workflow**，勾选一个或多个平台。默认只选 Windows x64。推送、拉取请求和定时任务均不会触发构建。

| 平台 | 构建目标 | 程序包 | 彩色 emoji | AVX2 和 ASS CUDA 合成 |
| --- | --- | --- | --- | --- |
| Windows x64 | `win64` | ZIP | 支持 | 支持 |
| Windows ARM64 | `winarm64` | ZIP | 支持 | 不提供 |
| Linux x64 | `linux64` | tar.xz | 支持 | 支持 |
| Linux ARM64 | `linuxarm64` | tar.xz | 支持 | 不提供 |

在运行页面的 **Artifacts** 下载对应的 `ffmpeg-<构建目标>-gpl-9.1-danmaku`。每个平台独立打包，内含程序包和同名的 `.sha256` 校验文件。解压后，Windows 使用 `bin/ffmpeg.exe`，Linux 使用 `bin/ffmpeg`。

如需发布，勾选 **Publish all verified packages as a GitHub Release**。所有选中平台的测试通过后，工作流会把这些程序包和汇总的 `checksums.sha256` 发布到同一个 Release。

## 压制原始 ASS

将 `input.flv` 和 `dm.ass` 替换为实际文件名。以下示例使用 PowerShell。

**CPU 渲染和混合**使用标准 ASS 参数。支持 AVX2 的 x86-64 处理器会自动加速部分 8 位像素格式，其他情况沿用通用混合路径。

```powershell
.\ffmpeg.exe -i input.flv -vf "ass=dm.ass" -c:v libx264 -crf 20 -c:a copy output.mp4
```

Linux 示例从 `fonts` 目录加载带 COLR v0 图层的字体。请在 ASS 样式中指定所用字体的名称。

```bash
./ffmpeg -i input.flv -vf "ass=dm.ass:fontsdir=fonts" -c:v libx264 -crf 20 -c:a copy output.mp4
```

**NVIDIA 解码、CUDA 合成和 AV1 NVENC 编码**让视频帧留在显存中。libass 在 CPU 上生成字幕遮罩。

```powershell
.\ffmpeg.exe -hwaccel cuda -hwaccel_output_format cuda -threads:v 2 -i input.flv `
  -vf "ass=dm.ass:cuda=1" -map 0:v:0 -map 0:a:0? `
  -fps_mode passthrough -enc_time_base:v 1:1000 -video_track_timescale 16000 `
  -c:v av1_nvenc -rc vbr -cq 36 -preset p5 -pix_fmt cuda -c:a copy output.mp4
```

- **彩色 emoji** 对 `ass` 和 `subtitles` 均自动生效。需要带 COLR v0 图层和 CPAL 调色板的字体，如 Windows 的 Segoe UI Emoji。可用 `fontsdir` 指定字体目录。纯 COLR v1、SVG、位图字体和站内图片表情不在此补丁的支持范围内。
- **`cuda=1`** 仅用于 `ass`，默认关闭。要求偶数宽高的 8 位 NV12 CUDA 帧、计算能力至少 7.5 的显卡和支持 PTX 8.3 的驱动。10 位输入可改用 CPU 混合。示例还要求支持 AV1 编码的显卡，有双编码引擎的设备可另加 `-split_encode_mode 2`。
- 如需截取前 10 秒测试，在输出文件名前加 `-t 10`。使用 `-fps_mode passthrough` 时，帧数取决于源时间戳。

## 本地复现

在 x64 Linux 或 WSL 下使用 Bash 和 Docker BuildKit。从仓库根目录执行，将 `target` 改成表中的任一构建目标。Docker 会复用对应的上游 GPL 9.1 依赖镜像，重新编译静态 libass，再构建 FFmpeg。ARM64 目标使用交叉编译。

```bash
target=win64
source util/vars.sh "$target" gpl 9.1-danmaku
docker build -f images/danmaku/Dockerfile --build-arg FFMPEG_TARGET="$TARGET" -t "$IMAGE" .
./build.sh "$target" gpl 9.1-danmaku
```

若要自行编译全部依赖，可用 `./makeimage.sh "$target" gpl 9.1-danmaku` 替代 `source` 和 `docker build` 两行。其他上游构建选项见下文。FFmpeg 补丁只由 `9.1-danmaku` 加载，libass 补丁在编译该依赖时自动应用。

- [FFmpeg n9.1 版本锁定](addins/9.1-danmaku.sh) · [ASS AVX2 和 CUDA 补丁](patches/ffmpeg/9.1-ass-danmaku.patch)
- [libass 源码版本与构建配置](scripts.d/50-libass.sh) · [COLR 补丁](patches/libass/libass-colr-emoji.patch)

补丁包含 CUDA 内核及预生成的 PTX，常规构建无需 GPU。修改内核后，可在带 CUDA Toolkit 12.3 的 Windows 上运行补丁中的 `libavfilter/make_ptx.py` 并更新补丁。

工作流在对应系统和架构上解压程序包，验证校验值、目标架构、彩色字形和时间戳。测试用字体由 fontTools 临时生成。x64 还检查 AVX2 回退、CUDA 参数和 AV1 NVENC 注册。以下为本地测试示例，`--cuda` 需要兼容的 NVIDIA 显卡，会逐帧比对 CPU 与 CUDA 合成结果。

```powershell
python -m pip install fonttools
python util/test_danmaku.py C:\path\to\bin\ffmpeg.exe --target win64
python util/test_danmaku.py C:\path\to\bin\ffmpeg.exe --cuda
```

## 上游通用构建选项

### Package List

For a list of included dependencies check the scripts.d directory.
Every file corresponds to its respective package.

### How to make a build

### Prerequisites

* bash
* docker

### Build Image

* `./makeimage.sh target variant [addin [addin] [addin] ...]`

### Build FFmpeg

* `./build.sh target variant [addin [addin] [addin] ...]`

On success, the archive will be in the `artifacts` subdir.

### Targets, Variants and Addins

Available targets:
* `win64` (x86_64 Windows)
* `winarm64` (ARM64 Windows)
* `win32` (x86 Windows)
* `linux64` (x86_64 Linux, glibc>=2.28, linux>=4.18)
* `linuxarm64` (arm64 (aarch64) Linux, glibc>=2.28, linux>=4.18)

The linuxarm64 target will not build some dependencies due to lack of arm64 (aarch64) architecture support or cross-compiling restrictions.

* `davs2` and `xavs2`: aarch64 support is broken.
* `libmfx` and `libva`: Library for Intel QSV, so there is no aarch64 support.

Available variants:
* `gpl` Includes all dependencies, even those that require full GPL instead of just LGPL.
* `lgpl` Lacking libraries that are GPL-only. Most prominently libx264 and libx265.
* `nonfree` Includes fdk-aac in addition to all the dependencies of the gpl variant.
* `gpl-shared` Same as gpl, but comes with the libav* family of shared libs instead of pure static executables.
* `lgpl-shared` Same again, but with the lgpl set of dependencies.
* `nonfree-shared` Same again, but with the nonfree set of dependencies.

All of those can be optionally combined with any combination of addins:
* `4.4`/`5.0`/`5.1`/`6.0`/`6.1`/`7.0`/`7.1`/`8.0`/`8.1`/`9.0`/`9.1` to build from the respective release branch instead of master.
* `debug` to not strip debug symbols from the binaries. This increases the output size by about 250MB.
* `lto` build all dependencies and ffmpeg with -flto=auto (HIGHLY EXPERIMENTAL, broken for Windows, sometimes works for Linux)
