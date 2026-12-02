#!/bin/bash
set -euo pipefail

ROOT=${1:-/opt/bylx}
cd "$ROOT"

echo "== Debian and architecture =="
# shellcheck disable=SC1091
. /etc/os-release
[ "$VERSION_CODENAME" = trixie ]
[ "$(dpkg --print-architecture)" = amd64 ]
printf '%s %s\n' "$PRETTY_NAME" "$(dpkg --print-architecture)"

echo "== XLibre signer fingerprint =="
EXPECTED=FDEED9221CC9963E0F1E0BAE5D3DD9CDC605A10D
ACTUAL=$(gpg --show-keys --with-colons config/archives/bylx-xlibre.key.chroot 2>/dev/null | awk -F: '$1=="fpr"{print $10; exit}')
[ "$ACTUAL" = "$EXPECTED" ]
echo "$ACTUAL"

echo "== Configure disposable APT state =="
install -m 0755 -d /etc/apt/trusted.gpg.d /etc/apt/preferences.d /etc/apt/sources.list.d
install -m 0644 config/archives/bylx-xlibre.key.chroot /etc/apt/trusted.gpg.d/bylx-xlibre.key.chroot.asc
install -m 0644 config/archives/bylx-xlibre.key.binary /etc/apt/trusted.gpg.d/bylx-xlibre.key.binary.asc
install -m 0644 config/archives/bylx.pref.chroot /etc/apt/preferences.d/bylx
install -m 0644 config/archives/bylx.pref.binary /etc/apt/preferences.d/bylx-binary

cat > /etc/apt/sources.list.d/debian.sources <<'EOF'
Types: deb
URIs: https://deb.debian.org/debian
Suites: trixie trixie-updates trixie-backports
Components: main contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg

Types: deb
URIs: https://deb.debian.org/debian-security
Suites: trixie-security
Components: main contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
EOF

cat > /etc/apt/sources.list.d/bylx-xlibre.sources <<'EOF'
Types: deb
URIs: https://xlibre-deb.github.io/debian/
Suites: trixie
Components: main
Architectures: amd64
Signed-By: /etc/apt/trusted.gpg.d/bylx-xlibre.key.chroot.asc
EOF

apt-get update

echo "== Package availability =="
missing=0
while IFS= read -r package; do
    case "$package" in
        ''|\#*) continue ;;
    esac
    if ! apt-cache show "$package" >/dev/null 2>&1; then
        echo "Missing package: $package" >&2
        missing=1
    fi
done < config/package-lists/bylx.list.chroot
[ "$missing" -eq 0 ]

echo "== XLibre and NVIDIA policy =="
apt-cache policy xlibre xserver-xlibre-core nvidia-driver nvidia-kernel-dkms
NVIDIA_CANDIDATE=$(apt-cache policy nvidia-kernel-dkms | awk '/Candidate:/ {print $2}')
case "$NVIDIA_CANDIDATE" in
    *~bpo13*) ;;
    *)
        echo "Expected the kernel-compatible NVIDIA Backports package, got: $NVIDIA_CANDIDATE" >&2
        exit 1
        ;;
esac

echo "== Full dependency simulation =="
mapfile -t packages < <(sed '/^[[:space:]]*#/d;/^[[:space:]]*$/d' config/package-lists/bylx.list.chroot)
apt-get -s install "${packages[@]}" > /tmp/bylx-apt-simulation.txt

if grep -Eq '^Inst (xorg|xserver-xorg|xserver-xorg-core|xserver-xorg-video-all|xserver-xorg-input-all|xwayland) ' /tmp/bylx-apt-simulation.txt; then
    echo "APT selected a real Xorg package despite ByLX pinning" >&2
    grep -E '^Inst (xorg|xserver-xorg|xserver-xorg-core|xwayland) ' /tmp/bylx-apt-simulation.txt >&2
    exit 1
fi

grep -E '^Inst (xlibre|xserver-xlibre-core|xfce4|nvidia-driver) ' /tmp/bylx-apt-simulation.txt
echo "Container preflight passed"
