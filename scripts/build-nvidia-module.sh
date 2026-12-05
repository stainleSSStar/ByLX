#!/bin/sh
set -eu

if [ "${BYLX_BUILD_NVIDIA_MODULE:-0}" != 1 ]; then
    exit 0
fi

export DEBIAN_FRONTEND=noninteractive

cat > /etc/apt/sources.list.d/bylx-nvidia.sources <<'EOF'
Types: deb
URIs: http://ftp.pl.debian.org/debian
Suites: trixie trixie-updates trixie-backports
Components: main contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp

Types: deb
URIs: https://deb.debian.org/debian-security
Suites: trixie-security
Components: main contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp
EOF

cat > /etc/apt/preferences.d/bylx-nvidia <<'EOF'
Package: nvidia-* firmware-nvidia-gsp libnvidia-* libgl*-nvidia* libegl-nvidia* libgles-nvidia* xserver-xorg-video-nvidia
Pin: release n=trixie-backports
Pin-Priority: 700
EOF

apt-get update
apt-get install -y --no-install-recommends \
    linux-headers-amd64 dkms build-essential

mkdir -p /etc/dkms/framework.conf.d
cat > /etc/dkms/framework.conf.d/99-bylx.conf <<'EOF'
parallel_jobs=1
EOF

attempt=1
while [ "$attempt" -le 3 ]; do
    if apt-get install -y --no-install-recommends nvidia-kernel-dkms; then
        break
    fi
    if [ "$attempt" -eq 3 ]; then
        echo "NVIDIA DKMS build failed after three attempts" >&2
        exit 1
    fi
    echo "NVIDIA DKMS build failed; retrying with a clean DKMS tree" >&2
    dpkg --remove --force-all nvidia-kernel-dkms >/dev/null 2>&1 || true
    rm -rf /var/lib/dkms/nvidia-current /usr/src/nvidia-current-*
    attempt=$((attempt + 1))
    sleep 5
done

KVER=$(find /lib/modules -mindepth 2 -maxdepth 2 -type l -path '*/build' -printf '%h\n' \
    | sed 's#^/lib/modules/##' | sort -V | tail -n 1)
if [ -z "$KVER" ] || [ ! -d "/lib/modules/$KVER/build" ]; then
    echo "Unable to determine the builder kernel version" >&2
    exit 1
fi

PACKAGE_VERSION=$(dpkg-query -W -f='${Version}' nvidia-kernel-dkms)
DKMS_VERSION=$(basename "$(find /var/lib/dkms/nvidia-current -mindepth 1 -maxdepth 1 -type d | head -n 1)")
if [ -z "$DKMS_VERSION" ] || [ ! -d "/var/lib/dkms/nvidia-current/$DKMS_VERSION" ]; then
    echo "Unable to determine the NVIDIA DKMS version" >&2
    exit 1
fi

ARTIFACT=.cache/nvidia
rm -rf "$ARTIFACT"
mkdir -p "$ARTIFACT/dkms" "$ARTIFACT/modules"

cp -a "/var/lib/dkms/nvidia-current/$DKMS_VERSION" "$ARTIFACT/dkms/"
cp -a /lib/modules/"$KVER"/updates/dkms/nvidia-current*.ko* "$ARTIFACT/modules/"
if [ -f /var/lib/dkms/mok.pub ]; then
    cp -a /var/lib/dkms/mok.pub "$ARTIFACT/"
fi

if find "$ARTIFACT" -type f -name '*.key' | grep -q .; then
    echo "Refusing to package a private DKMS key" >&2
    exit 1
fi

printf '%s\n' "$KVER" > "$ARTIFACT/kver"
printf '%s\n' "$PACKAGE_VERSION" > "$ARTIFACT/package-version"
printf '%s\n' "$DKMS_VERSION" > "$ARTIFACT/dkms-version"
echo "Prepared NVIDIA $PACKAGE_VERSION modules for $KVER"
