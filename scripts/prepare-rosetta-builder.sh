#!/bin/sh
set -eu

if [ "${BYLX_ROSETTA_CHROOT:-0}" != 1 ]; then
    exit 0
fi

REAL_CHROOT=$(command -v chroot)
cat > /usr/local/bin/chroot <<EOF
#!/bin/sh
set -eu
root=\$1
shift
mounted_proc=0
mounted_sys=0
cleanup() {
    if [ "\$mounted_sys" -eq 1 ]; then
        umount "\$root/sys" 2>/dev/null || true
    fi
    if [ "\$mounted_proc" -eq 1 ]; then
        umount "\$root/proc" 2>/dev/null || true
    fi
}
trap cleanup EXIT INT TERM
if ! mountpoint -q "\$root/proc"; then
    mount -t proc proc "\$root/proc"
    mounted_proc=1
fi
if ! mountpoint -q "\$root/sys"; then
    mount -t sysfs sys "\$root/sys"
    mounted_sys=1
fi
"$REAL_CHROOT" "\$root" "\$@"
EOF
chmod 0755 /usr/local/bin/chroot
