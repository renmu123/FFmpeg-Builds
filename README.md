# FFmpeg 弹幕压制版

本 fork 基于 [FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds)。手动工作流生成 **Windows x64 GPL 静态版 FFmpeg 9.1**，包含 ffmpeg、ffprobe 及上游构建启用的编解码器。

## 在 GitHub 上构建

打开 [Actions → Build FFmpeg](https://github.com/renmu123/FFmpeg-Builds/actions/workflows/build.yml)，选择 **Run workflow**。默认只上传构建产物。勾选 **Publish the verified ZIP as a GitHub Release** 后，Windows 测试通过才会创建 Release。推送、拉取请求和定时任务均不会触发构建。

在运行页面的 **Artifacts** 下载 `ffmpeg-win64-gpl-9.1-danmaku`。外层压缩包中包含程序 ZIP 和 `checksums.sha256`。解压程序 ZIP 后，在 `bin` 目录运行下列命令，或把播放器、压制工具的 FFmpeg 路径指向 `bin/ffmpeg.exe`。

## 压制原始 ASS

将 `input.flv` 和 `dm.ass` 替换为实际文件名。以下示例使用 PowerShell。

**CPU 渲染和混合**采用 4 个独立的 libass 渲染器。支持 AVX2 的 x86-64 处理器会自动加速部分 8 位像素格式，其他情况沿用通用混合路径。

```powershell
.\ffmpeg.exe -i input.flv -vf "ass=dm.ass:workers=4" -c:v libx264 -crf 20 -c:a copy output.mp4
```

**NVIDIA 解码、CUDA 合成和 AV1 NVENC 编码**让视频帧留在显存中。libass 在 CPU 上生成字幕遮罩。

```powershell
.\ffmpeg.exe -hwaccel cuda -hwaccel_output_format cuda -threads:v 2 -i input.flv `
  -vf "ass=dm.ass:workers=2:cuda=1" -map 0:v:0 -map 0:a:0? `
  -fps_mode passthrough -enc_time_base:v 1:1000 -video_track_timescale 16000 `
  -c:v av1_nvenc -rc vbr -cq 36 -preset p5 -pix_fmt cuda -c:a copy output.mp4
```

- **彩色 emoji** 对 `ass` 和 `subtitles` 均自动生效。需要带 COLR v0 图层和 CPAL 调色板的字体，如 Windows 的 Segoe UI Emoji。可用 `fontsdir` 指定字体目录。纯 COLR v1、SVG、位图字体和站内图片表情不在此补丁的支持范围内。
- **`workers`** 仅用于 `ass`，范围 1–16，默认 1，实际并发受滤镜线程数限制。最大额外等待为 `workers - 1` 帧。显式定位的滚动弹幕适合并行渲染。依赖前帧自动避碰结果的字幕建议保留默认值。
- **`cuda=1`** 仅用于 `ass`，默认关闭。要求偶数宽高的 8 位 NV12 CUDA 帧、计算能力至少 7.5 的显卡和支持 PTX 8.3 的驱动。10 位输入可改用 CPU 混合。示例还要求支持 AV1 编码的显卡，有双编码引擎的设备可另加 `-split_encode_mode 2`。
- 如需截取前 10 秒测试，在输出文件名前加 `-t 10`。使用 `-fps_mode passthrough` 时，帧数取决于源时间戳。

## 本地复现

在 Linux 或 WSL 下使用 Bash 和 Docker BuildKit。从仓库根目录执行，复用上游的 Win64 GPL 9.1 依赖镜像，重新编译静态 libass，再构建 FFmpeg。

```bash
source util/vars.sh win64 gpl 9.1-danmaku
docker build -f images/danmaku/Dockerfile -t "$IMAGE" .
./build.sh win64 gpl 9.1-danmaku
```

若要自行编译全部依赖，可用 `./makeimage.sh win64 gpl 9.1-danmaku` 替代前两行。其他上游构建选项见下文。FFmpeg 补丁只由 `9.1-danmaku` 加载，libass 补丁在编译该依赖时自动应用。

- [FFmpeg n9.1 版本锁定](addins/9.1-danmaku.sh) · [ASS 并行、AVX2 和 CUDA 补丁](patches/ffmpeg/9.1-ass-danmaku.patch)
- [libass 源码版本与构建配置](scripts.d/50-libass.sh) · [COLR 补丁](patches/libass/libass-colr-emoji.patch)

补丁包含 CUDA 内核及预生成的 PTX，常规构建无需 GPU。修改内核后，可在带 CUDA Toolkit 12.3 的 Windows 上运行补丁中的 `libavfilter/make_ptx.py` 并更新补丁。

在 Windows 仓库根目录执行以下检查。第一条由工作流自动执行，第二条还会在本机 NVIDIA 显卡上逐帧比对 CPU 与 CUDA 的合成结果。

```powershell
python util/test_danmaku.py C:\path\to\bin\ffmpeg.exe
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

On success, the resulting zip file will be in the `artifacts` subdir.

### Targets, Variants and Addins

Available targets:
* `win64` (x86_64 Windows)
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
