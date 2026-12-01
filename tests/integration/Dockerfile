# awtrix-linux, the AWTRIX NG firmware as a Linux program, for the integration
# tests. The firmware has its own license (PolyForm Noncommercial 1.0.0). It is
# downloaded while the image is built, and the image is not to be published.
#
# Only the base image, the version of PlatformIO and the commit of the firmware
# are pinned. The packages of Ubuntu and what PlatformIO downloads can differ
# from one build to the next.

# Ubuntu 24.04
FROM ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b AS base

FROM base AS build
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential ca-certificates cmake git libjpeg-turbo8-dev liblzma-dev \
        libssl-dev python3-venv \
    && rm -rf /var/lib/apt/lists/*

# PlatformIO downloads the libraries that the build needs.
ENV PLATFORMIO_SETTING_ENABLE_TELEMETRY=No
RUN python3 -m venv /opt/platformio \
    && /opt/platformio/bin/pip install --no-cache-dir platformio==6.2.0

# AWTRIX NG 1.3.0. Unlike the tag of the release, the commit cannot change.
ARG AWTRIX_COMMIT=8137cee22bc133e7edc7fa6702be0d9349aa395b
WORKDIR /src
RUN git init --quiet \
    && git fetch --quiet --depth 1 \
        https://github.com/Blueforcer/awtrix-ng.git "$AWTRIX_COMMIT" \
    && git checkout --quiet --detach FETCH_HEAD
RUN /opt/platformio/bin/pio pkg install -e native
# Only the program, without the tests of the firmware.
RUN cmake --preset host -DBUILD_TESTING=OFF \
    && cmake --build --preset host --target awtrix-linux --parallel 4

FROM base
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates libjpeg-turbo8 liblzma5 libssl3t64 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system awtrix \
    && install -d -o awtrix -g awtrix /data
COPY --from=build /src/build/host/awtrix-linux /src/webui/index.html /opt/awtrix/
USER awtrix
# Without --lan and --listen, the program is only reachable inside the container.
ENTRYPOINT ["/opt/awtrix/awtrix-linux", "--data", "/data", "--port", "8080", \
    "--lan", "--listen", "0.0.0.0", "--webui", "/opt/awtrix/index.html"]
