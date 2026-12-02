#!/bin/sh
set -eu

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

if [ "$(id -u)" -ne 0 ]; then
    echo "build.sh must run as root inside the builder container" >&2
    exit 1
fi

if [ "$(uname -m)" != x86_64 ]; then
    mount -t binfmt_misc binfmt_misc /proc/sys/fs/binfmt_misc 2>/dev/null || true
    update-binfmts --enable qemu-x86_64 >/dev/null 2>&1 || true
    if [ ! -e /proc/sys/fs/binfmt_misc/qemu-x86_64 ]; then
        echo "QEMU x86_64 binfmt handler is unavailable" >&2
        exit 1
    fi
    echo 1 > /proc/sys/fs/binfmt_misc/qemu-x86_64
    grep -q '^enabled' /proc/sys/fs/binfmt_misc/qemu-x86_64
fi

if [ ! -f config/package-lists/bylx.list.chroot ]; then
    echo "Missing ByLX package list" >&2
    exit 1
fi

SOURCE_DIRTY=false
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    SOURCE_COMMIT=$(git rev-parse HEAD 2>/dev/null || echo unborn)
    SOURCE_DATE_EPOCH=$(git show -s --format=%ct HEAD 2>/dev/null || echo 0)
    if [ -n "$(git status --porcelain)" ]; then
        SOURCE_DIRTY=true
    fi
else
    SOURCE_COMMIT=unknown
    SOURCE_DATE_EPOCH=0
    SOURCE_DIRTY=true
fi
export SOURCE_COMMIT SOURCE_DATE_EPOCH SOURCE_DIRTY

lb clean --all

lb config \
    --architecture amd64 \
    --distribution trixie \
    --debootstrap-options "--include=ca-certificates" \
    --binary-images iso-hybrid \
    --bootloaders "syslinux grub-efi" \
    --debian-installer none \
    --archive-areas "main contrib non-free non-free-firmware" \
    --mirror-chroot https://deb.debian.org/debian \
    --mirror-binary https://deb.debian.org/debian \
    --mirror-binary-security https://deb.debian.org/debian-security \
    --security true \
    --updates true \
    --backports true \
    --apt-recommends true \
    --checksums sha256 \
    --iso-application "ByLX" \
    --iso-preparer "ByLX" \
    --iso-publisher "ByLX" \
    --iso-volume "ByLX 13 amd64"

if [ "${BYLX_PREBUILT_NVIDIA:-0}" = 1 ]; then
    mkdir -p config/includes.chroot_before_packages/etc/dkms
    : > config/includes.chroot_before_packages/etc/dkms/no-autoinstall
    mkdir -p config/includes.chroot_after_packages/opt
    rm -rf config/includes.chroot_after_packages/opt/bylx-nvidia
    cp -a .cache/nvidia config/includes.chroot_after_packages/opt/bylx-nvidia
fi

lb build

ISO=$(find . -maxdepth 1 -type f -name '*.iso' | head -n 1)
if [ -z "$ISO" ] || [ ! -f "$ISO" ]; then
    echo "live-build did not produce an ISO" >&2
    exit 1
fi

mkdir -p out
cp "$ISO" out/ByLX-13-amd64.iso
(
    cd out
    sha256sum ByLX-13-amd64.iso > ByLX-13-amd64.iso.sha256
)

if [ -d chroot ]; then
    # shellcheck disable=SC2016
    chroot chroot dpkg-query -W -f='${Package}\t${Version}\n' > out/ByLX-13-amd64.packages.tsv
else
    : > out/ByLX-13-amd64.packages.tsv
fi

BUILD_DATE=$(date -u +%Y-%m-%dT%H:%M:%SZ)
LIVE_BUILD_VERSION=$(lb --version 2>/dev/null | head -n 1 || true)
PACKAGE_COUNT=$(wc -l < out/ByLX-13-amd64.packages.tsv | tr -d ' ')
ISO_SIZE=$(stat -c %s out/ByLX-13-amd64.iso)
ISO_SHA256=$(sha256sum out/ByLX-13-amd64.iso | awk '{print $1}')

jq -n \
    --arg product "ByLX" \
    --arg version "13" \
    --arg architecture "amd64" \
    --arg source_commit "$SOURCE_COMMIT" \
    --arg source_date_epoch "$SOURCE_DATE_EPOCH" \
    --argjson source_dirty "$SOURCE_DIRTY" \
    --arg build_date "$BUILD_DATE" \
    --arg builder_image "${BUILDER_IMAGE:-local}" \
    --arg live_build_version "$LIVE_BUILD_VERSION" \
    --arg iso_sha256 "$ISO_SHA256" \
    --argjson iso_size "$ISO_SIZE" \
    --argjson package_count "$PACKAGE_COUNT" \
    '{product:$product,version:$version,architecture:$architecture,source_commit:$source_commit,source_date_epoch:$source_date_epoch,source_dirty:$source_dirty,build_date:$build_date,builder_image:$builder_image,live_build_version:$live_build_version,iso_sha256:$iso_sha256,iso_size_bytes:$iso_size,package_count:$package_count}' \
    > out/ByLX-13-amd64.build-manifest.json

echo "Built $ROOT/out/ByLX-13-amd64.iso"
sha256sum out/ByLX-13-amd64.iso
