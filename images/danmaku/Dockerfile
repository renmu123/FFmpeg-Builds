# Reuse the upstream toolchain and codecs, replacing its static libass before
# build.sh links FFmpeg. The regular makeimage.sh path uses the same recipe.
FROM ghcr.io/ffmpeg-builds/ffmpeg-builds/win64-gpl-9.1:latest

RUN --mount=src=scripts.d/50-libass.sh,dst=/stage.sh \
    --mount=src=patches/libass,dst=/patches \
    bash -e -c ' \
        source /stage.sh; \
        git-mini-clone "$SCRIPT_REPO" "$SCRIPT_COMMIT" /src-libass; \
        cd /src-libass; \
        ffbuild_dockerbuild; \
        test -s "$FFBUILD_DESTPREFIX/lib/libass.a"; \
        cp -a "$FFBUILD_DESTPREFIX/." "$FFBUILD_PREFIX/"; \
        cd / && rm -rf /src-libass "$FFBUILD_DESTPREFIX"'
