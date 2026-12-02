#!/bin/bash
set -euo pipefail

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
ISO=${1:-$ROOT/out/ByLX-13-amd64.iso}
WORK=${BYLX_SMOKE_DIR:-$ROOT/out/smoke}
TIMEOUT=${BYLX_SMOKE_TIMEOUT:-600}
DESKTOP_WAIT=${BYLX_SMOKE_DESKTOP_WAIT:-300}

if [ ! -f "$ISO" ]; then
    echo "ISO not found: $ISO" >&2
    exit 1
fi

mkdir -p "$WORK"

echo "== ISO boot metadata =="
xorriso -indev "$ISO" -report_el_torito > "$WORK/xorriso-report.txt" 2>&1
xorriso -indev "$ISO" -report_system_area >> "$WORK/xorriso-report.txt" 2>&1
cat "$WORK/xorriso-report.txt"

if ! grep -qi 'El Torito' "$WORK/xorriso-report.txt"; then
    echo "No El Torito boot catalog found" >&2
    exit 1
fi

OVMF=${OVMF_CODE:-}
OVMF_VARS=${OVMF_VARS:-}
if [ -z "$OVMF" ]; then
    OVMF=$(find /usr/share/OVMF -maxdepth 1 -type f -name 'OVMF_CODE*.fd' 2>/dev/null | sort | head -n 1 || true)
fi
if [ -z "$OVMF_VARS" ]; then
    OVMF_VARS=$(find /usr/share/OVMF -maxdepth 1 -type f -name 'OVMF_VARS*.fd' 2>/dev/null | sort | head -n 1 || true)
fi
if [ -z "$OVMF" ] || [ -z "$OVMF_VARS" ]; then
    echo "OVMF firmware not found; UEFI smoke test cannot run" >&2
    exit 1
fi

run_qemu() {
    local mode=$1
    local display=$2
    local monitor_port=$3
    local bios_args=()
    local dir="$WORK/$mode"
    local monitor="127.0.0.1:$monitor_port"
    local serial="$dir/serial.log"
    local qemu_log="$dir/qemu.log"
    local ppm="$dir/screen.ppm"
    local png="$dir/screen.png"
    local boot_ppm="$dir/boot.ppm"
    local boot_png="$dir/boot.png"
    local vars="$dir/OVMF_VARS.fd"
    local pid

    mkdir -p "$dir"
    rm -f "$serial" "$ppm" "$png" "$boot_ppm" "$boot_png" "$qemu_log" "$vars"

    if [ "$mode" = uefi ]; then
        cp "$OVMF_VARS" "$vars"
        bios_args=(
            -drive "if=pflash,format=raw,unit=0,readonly=on,file=$OVMF"
            -drive "if=pflash,format=raw,unit=1,file=$vars"
        )
    fi

    qemu-system-x86_64 \
        -accel tcg \
        -smp 4 \
        -m 4096 \
        -cdrom "$ISO" \
        -boot d \
        -display none \
        -vga std \
        -vnc "127.0.0.1:$display" \
        -monitor "tcp:$monitor,server=on,wait=off" \
        -serial "file:$serial" \
        -no-reboot \
        "${bios_args[@]}" \
        > "$qemu_log" 2>&1 &
    pid=$!

    local elapsed=0
    local boot_seen=0
    local desktop_deadline=$DESKTOP_WAIT
    while [ "$elapsed" -lt "$TIMEOUT" ]; do
        printf 'screendump %s\n' "$ppm" | socat - "TCP:$monitor" >/dev/null 2>&1 || true
        if [ -s "$ppm" ]; then
            local mean
            mean=$(convert "$ppm" -format '%[fx:mean]' info: 2>/dev/null || echo 0)
            if [ "$boot_seen" -eq 0 ] && awk -v m="$mean" 'BEGIN { exit !(m > 0.004) }'; then
                cp "$ppm" "$boot_ppm"
                boot_seen=1
            fi
        fi

        # The live-build GRUB menu waits for input when no console is attached.
        if [ "$elapsed" -ge 30 ] && [ "$elapsed" -le 120 ] && [ $((elapsed % 30)) -eq 0 ]; then
            printf 'sendkey ret\n' | socat - "TCP:$monitor" >/dev/null 2>&1 || true
        fi

        if [ "$boot_seen" -eq 1 ] && [ "$elapsed" -ge "$desktop_deadline" ]; then
            printf 'screendump %s\n' "$ppm" | socat - "TCP:$monitor" >/dev/null 2>&1 || true
            break
        fi
        if ! kill -0 "$pid" 2>/dev/null; then
            break
        fi
        sleep 10
        elapsed=$((elapsed + 10))
    done

    kill "$pid" >/dev/null 2>&1 || true
    wait "$pid" 2>/dev/null || true

    if [ ! -s "$ppm" ]; then
        echo "$mode boot produced no screenshot" >&2
        return 1
    fi

    convert "$ppm" "$png"
    if [ -s "$boot_ppm" ]; then
        convert "$boot_ppm" "$boot_png"
        echo "$mode boot screenshot: $boot_png"
    fi
    echo "$mode screenshot: $png"
    echo "$mode serial log: $serial"
}

run_qemu bios 1 4444
run_qemu uefi 2 4445

echo "Smoke tests completed"
