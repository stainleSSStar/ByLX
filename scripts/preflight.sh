#!/bin/sh
set -eu

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)

for file in \
    Dockerfile \
    config/package-lists/bylx.list.chroot \
    config/archives/bylx-xlibre.list.chroot \
    config/archives/bylx-xlibre.key.chroot \
    config/archives/bylx-brave.list.chroot \
    config/archives/bylx-brave.key.chroot \
    config/archives/bylx-brave.list.binary \
    config/archives/bylx-brave.key.binary \
    scripts/build.sh \
    scripts/build-docker.sh
do
    if [ ! -f "$ROOT/$file" ]; then
        echo "Missing required file: $file" >&2
        exit 1
    fi
done

if ! command -v docker >/dev/null 2>&1; then
    echo "Docker CLI is not installed" >&2
    exit 1
fi

if ! docker info >/dev/null 2>&1; then
    echo "Docker daemon is unavailable" >&2
    echo "Start it with: colima start bylx-amd64 --arch x86_64 --vm-type qemu --cpu 6 --memory 12 --disk 200" >&2
    exit 1
fi

echo "Host preflight passed"
docker version --format 'Client {{.Client.Version}} / Server {{.Server.Version}}'
docker info --format 'Docker architecture {{.Architecture}} / OS {{.OSType}}'
