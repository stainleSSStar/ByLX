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
mkdir -p "$ROOT/.cache"
STAGE_DIR=$(mktemp -d "$ROOT/.cache/bylx-build.XXXXXX")

cleanup() {
    docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
    if [ -n "$ARTIFACT_DIR" ]; then
        rm -rf "$ARTIFACT_DIR"
    fi
    rm -rf "$STAGE_DIR"
}
trap cleanup EXIT INT TERM

SOURCE_COMMIT=unknown
SOURCE_DATE_EPOCH=0
SOURCE_DIRTY=true
if git -C "$ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    SOURCE_COMMIT=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unborn)
    SOURCE_DATE_EPOCH=$(git -C "$ROOT" show -s --format=%ct HEAD 2>/dev/null || echo 0)
    SOURCE_DIRTY=false
    if [ -n "$(git -C "$ROOT" status --porcelain)" ]; then
        SOURCE_DIRTY=true
    fi
fi

if [ "$SOURCE_DIRTY" = true ] && [ "${BYLX_ALLOW_DIRTY:-0}" != 1 ]; then
    echo "Refusing to build from a dirty or non-Git source tree; set BYLX_ALLOW_DIRTY=1 for development builds" >&2
    exit 1
fi

# The source snapshot goes through a temporary tarball instead of a pipe: a
# pipeline would hide a failing `git archive` behind tar's exit status and
# produce a silently source-less build.
if [ "$SOURCE_DIRTY" = false ]; then
    git -C "$ROOT" archive HEAD > "$STAGE_DIR/.source.tar"
    tar -x -f "$STAGE_DIR/.source.tar" -C "$STAGE_DIR"
    rm -f "$STAGE_DIR/.source.tar"
else
    tar -C "$ROOT" \
        --exclude=.git --exclude=.cache --exclude=out --exclude=binary \
        --exclude=cache --exclude=chroot --exclude=.build --exclude=logs --exclude=tmp \
        --exclude='*.iso' --exclude='*.img' --exclude='*.qcow2' --exclude='*.vmdk' \
        --exclude='*.log' --exclude='*.pem' --exclude='*.key' \
        --exclude=.env --exclude='.env.*' -cf "$STAGE_DIR/.source.tar" .
    tar -x -f "$STAGE_DIR/.source.tar" -C "$STAGE_DIR"
    rm -f "$STAGE_DIR/.source.tar"
fi

docker build --platform "$PLATFORM" -f "$STAGE_DIR/$DOCKERFILE" -t "$IMAGE" "$STAGE_DIR"
IMAGE_ID=$(docker image inspect --format '{{.Id}}' "$IMAGE")

if [ "$PREBUILD_NVIDIA" -eq 1 ]; then
    NVIDIA_IMAGE=${BYLX_NVIDIA_BUILDER_IMAGE:-bylx-builder:13-amd64}
    docker build --platform linux/amd64 -f "$STAGE_DIR/Dockerfile.amd64" -t "$NVIDIA_IMAGE" "$STAGE_DIR"

    ARTIFACT_DIR="$ROOT/.cache/nvidia-prebuilt"
    rm -rf "$ARTIFACT_DIR"
    mkdir -p "$ARTIFACT_DIR"
    docker run --rm --platform linux/amd64 \
        --mount type=bind,source="$STAGE_DIR",target=/work,readonly \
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
    --mount type=bind,source="$STAGE_DIR",target=/work,readonly \
    -e BUILDER_IMAGE="$IMAGE" \
    -e BUILDER_IMAGE_ID="$IMAGE_ID" \
    -e SOURCE_COMMIT="$SOURCE_COMMIT" \
    -e SOURCE_DATE_EPOCH="$SOURCE_DATE_EPOCH" \
    -e SOURCE_DIRTY="$SOURCE_DIRTY" \
    "$@" \
    "$IMAGE" \
    /bin/bash -lc 'cp -a /work/. /opt/bylx/ && if [ "${BYLX_PREBUILT_NVIDIA:-0}" = 1 ]; then mkdir -p /opt/bylx/.cache && cp -a /opt/bylx-nvidia /opt/bylx/.cache/nvidia; fi && cd /opt/bylx && ./scripts/build.sh'

docker start -a "$CONTAINER"
mkdir -p "$ROOT/out"
docker cp "$CONTAINER:/opt/bylx/out/." "$ROOT/out/"

echo "Artifacts copied to $ROOT/out"
