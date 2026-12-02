#!/bin/sh
set -eu

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)

if ! docker info >/dev/null 2>&1; then
    echo "Docker is not available. On Apple Silicon, start an amd64 Colima VM with:" >&2
    echo "  colima start bylx-amd64 --arch x86_64 --vm-type qemu --cpu 6 --memory 12 --disk 200" >&2
    exit 1
fi

DOCKER_ARCH=$(docker info --format '{{.Architecture}}' 2>/dev/null || true)
case "${BYLX_FORCE_PLATFORM:-}" in
    linux/amd64)
        TARGET_ARCH=x86_64
        ;;
    linux/arm64)
        TARGET_ARCH=aarch64
        ;;
    "")
        case "$DOCKER_ARCH" in
            x86_64|amd64)
                TARGET_ARCH=x86_64
                ;;
            aarch64|arm64)
                TARGET_ARCH=aarch64
                ;;
            *)
                TARGET_ARCH=$(uname -m)
                ;;
        esac
        ;;
    *)
        echo "Unsupported forced platform: ${BYLX_FORCE_PLATFORM}" >&2
        exit 1
        ;;
esac

case "$TARGET_ARCH" in
    arm64|aarch64)
        PLATFORM=linux/arm64
        DOCKERFILE=Dockerfile
        DEFAULT_IMAGE=bylx-builder:13-arm64
        PREBUILD_NVIDIA=1
        ;;
    x86_64|amd64)
        PLATFORM=linux/amd64
        DOCKERFILE=Dockerfile.amd64
        DEFAULT_IMAGE=bylx-builder:13-amd64
        PREBUILD_NVIDIA=0
        ;;
    *)
        echo "Unsupported builder architecture: $TARGET_ARCH" >&2
        exit 1
        ;;
esac
IMAGE=${BYLX_BUILDER_IMAGE:-$DEFAULT_IMAGE}
CONTAINER=bylx-build-$$
ARTIFACT_DIR=

cleanup() {
    docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
    if [ -n "$ARTIFACT_DIR" ]; then
        rm -rf "$ARTIFACT_DIR"
    fi
}
trap cleanup EXIT INT TERM

docker build --platform "$PLATFORM" -f "$ROOT/$DOCKERFILE" -t "$IMAGE" "$ROOT"

if [ "$PREBUILD_NVIDIA" -eq 1 ]; then
    NVIDIA_IMAGE=${BYLX_NVIDIA_BUILDER_IMAGE:-bylx-builder:13-amd64}
    docker build --platform linux/amd64 -f "$ROOT/Dockerfile.amd64" -t "$NVIDIA_IMAGE" "$ROOT"

    ARTIFACT_DIR="$ROOT/.cache/nvidia-prebuilt"
    rm -rf "$ARTIFACT_DIR"
    mkdir -p "$ARTIFACT_DIR"
    docker run --rm --platform linux/amd64 \
        --mount type=bind,source="$ROOT",target=/work,readonly \
        -v "$ARTIFACT_DIR:/artifact" \
        "$NVIDIA_IMAGE" \
        /bin/bash -lc 'cp -a /work/. /opt/bylx/ && cd /opt/bylx && BYLX_BUILD_NVIDIA_MODULE=1 ./scripts/build-nvidia-module.sh && cp -a .cache/nvidia /artifact/'

    set -- \
        -v "$ARTIFACT_DIR/nvidia:/opt/bylx-nvidia:ro" \
        -e BYLX_PREBUILT_NVIDIA=1
else
    set -- -e BYLX_PREBUILT_NVIDIA=0
fi

docker create \
    --name "$CONTAINER" \
    --platform "$PLATFORM" \
    --privileged \
    --mount type=bind,source="$ROOT",target=/work,readonly \
    -e BUILDER_IMAGE="$IMAGE" \
    "$@" \
    "$IMAGE" \
    /bin/bash -lc 'cp -a /work/. /opt/bylx/ && if [ "${BYLX_PREBUILT_NVIDIA:-0}" = 1 ]; then mkdir -p /opt/bylx/.cache && cp -a /opt/bylx-nvidia /opt/bylx/.cache/nvidia; fi && cd /opt/bylx && ./scripts/build.sh'

docker start -a "$CONTAINER"
mkdir -p "$ROOT/out"
docker cp "$CONTAINER:/opt/bylx/out/." "$ROOT/out/"

echo "Artifacts copied to $ROOT/out"
