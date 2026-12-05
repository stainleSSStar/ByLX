#!/usr/bin/env python3
import argparse
import base64
import json
import os
import re
import select
import shlex
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(command, **kwargs):
    return subprocess.run(command, check=True, text=True, capture_output=True, **kwargs)


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def find_ovmf():
    code = os.environ.get("OVMF_CODE")
    vars_file = os.environ.get("OVMF_VARS")
    candidates = [
        Path("/usr/share/OVMF/OVMF_CODE_4M.fd"),
        Path("/opt/homebrew/share/qemu/edk2-x86_64-code.fd"),
    ]
    var_candidates = [
        Path("/usr/share/OVMF/OVMF_VARS_4M.fd"),
        Path("/opt/homebrew/share/qemu/edk2-i386-vars.fd"),
    ]
    if not code:
        code = next((str(path) for path in candidates if path.is_file()), None)
    if not vars_file:
        vars_file = next((str(path) for path in var_candidates if path.is_file()), None)
    if not code or not vars_file:
        raise RuntimeError("OVMF code or variable store not found")
    return code, vars_file


def validate_metadata(iso, work):
    el_torito = run(["xorriso", "-indev", str(iso), "-report_el_torito"]).stdout
    system_area = run(["xorriso", "-indev", str(iso), "-report_system_area"]).stdout
    report = el_torito + "\n" + system_area
    (work / "xorriso-report.txt").write_text(report)

    checks = {
        "bios_image": bool(re.search(r"El Torito boot img\s*:\s*1\s+BIOS", el_torito)),
        "bios_path": "/isolinux/isolinux.bin" in el_torito,
        "uefi_image": bool(re.search(r"El Torito boot img\s*:\s*2\s+UEFI", el_torito)),
        "uefi_path": "/boot/grub/efi.img" in el_torito,
        "mbr_hybrid": "MBR isohybrid" in system_area,
        # Match the report's own "GPT   : N Info" line; the summary line also
        # contains the word GPT and would satisfy a plain substring test.
        "gpt": bool(re.search(r"^GPT\s+:", system_area, re.M)),
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise RuntimeError("ISO metadata validation failed: " + ", ".join(failed))
    return checks


INITRD_DECODERS = (
    (b"\x1f\x8b", "gzip -dc"),
    (b"\x28\xb5\x2f\xfd", "zstd -dc"),
    (b"\xfd7zXZ\x00", "xz -dc"),
    (b"\x04\x22\x4d\x18", "lz4 -dc"),
)

PLYMOUTH_INITRD_FILES = (
    "plymouth/themes/bylx/bylx.plymouth",
    "plymouth/themes/bylx/bylx.script",
    "plymouth/themes/bylx/logo.png",
)

# The splash that is actually shown at boot comes from the initramfs, not from
# the rootfs, so the theme has to be selected inside the initramfs too.
PLYMOUTH_INITRD_CONFIG = "etc/plymouth/plymouthd.conf"
PLYMOUTH_INITRD_THEME_PATTERN = r"^Theme[[:blank:]]*=[[:blank:]]*bylx$"

# xfce4-terminal uses background-darkness as the alpha channel of the terminal
# background (terminal-screen.c), so 0.60 means 60% opaque over the desktop.
TERMINAL_ALPHA = 0.60


def _search_initrd(path, grep_arguments, attempts=200):
    """Run grep over every plausible segment of a concatenated initramfs.

    An initramfs is a concatenation of cpio archives, usually an uncompressed
    one followed by a compressed one, so each candidate segment is decompressed
    separately instead of assuming a single stream. `attempts` bounds how many
    magic-byte offsets are tried per compression format; the bound is generous
    because a real initrd contains thousands of false-positive magic bytes.

    When nothing matches and a decoder binary is unavailable, "absent" cannot
    be told apart from "undecodable", so that is raised instead of returning
    False and reporting a missing theme.
    """
    data = path.read_bytes()
    quoted_path = shlex.quote(str(path))
    unavailable = []
    for magic, decoder in INITRD_DECODERS:
        binary = decoder.split()[0]
        if shutil.which(binary) is None:
            unavailable.append(binary)
            continue
        start = 0
        tried = 0
        while tried < attempts:
            offset = data.find(magic, start)
            if offset < 0:
                break
            start = offset + 1
            tried += 1
            command = (
                f"tail -c +{offset + 1} {quoted_path} | {decoder} 2>/dev/null "
                f"| grep -q {grep_arguments}"
            )
            if subprocess.run(["/bin/bash", "-c", command]).returncode == 0:
                return True
    if unavailable:
        raise RuntimeError(
            "initrd validation could not inspect every segment; missing decoders: "
            + ", ".join(sorted(set(unavailable)))
        )
    return False


def initrd_contains(path, needle, attempts=200):
    """Search a concatenated initramfs for a literal path."""
    if needle.encode() in path.read_bytes():
        return True
    return _search_initrd(path, f"-F -- {shlex.quote(needle)}", attempts)


def initrd_matches(path, pattern, attempts=200):
    """Search a concatenated initramfs for an extended regular expression."""
    return _search_initrd(path, f"-E -- {shlex.quote(pattern)}", attempts)


def validate_initrd(iso, work):
    """The initrd shipped in the ISO must carry and select the ByLX theme."""
    listing = run(["xorriso", "-indev", str(iso), "-lsl", "/live"]).stdout
    names = re.findall(r"'(initrd\.img[^']*)'", listing)
    if not names:
        raise RuntimeError("ISO does not contain /live/initrd.img")
    name = "initrd.img" if "initrd.img" in names else names[0]
    target = work / "initrd.img"
    try:
        run([
            "xorriso", "-indev", str(iso), "-osirrox", "on",
            "-extract", f"/live/{name}", str(target),
        ])
        checks = {path: initrd_contains(target, path) for path in PLYMOUTH_INITRD_FILES}
        checks[PLYMOUTH_INITRD_CONFIG] = initrd_contains(target, PLYMOUTH_INITRD_CONFIG)
        checks[f"Theme=bylx in {PLYMOUTH_INITRD_CONFIG}"] = initrd_matches(
            target, PLYMOUTH_INITRD_THEME_PATTERN
        )
    finally:
        target.unlink(missing_ok=True)
    failed = [path for path, ok in checks.items() if not ok]
    if failed:
        raise RuntimeError("initrd is missing the ByLX Plymouth theme: " + ", ".join(failed))
    return checks


class QMPClient:
    def __init__(self, port, timeout=30):
        deadline = time.time() + timeout
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", port), timeout=2)
                break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.2)
        self.sock.settimeout(10)
        self.stream = self.sock.makefile("rwb", buffering=0)
        greeting = self._read()
        if "QMP" not in greeting:
            raise RuntimeError(f"Unexpected QMP greeting: {greeting}")
        self.command("qmp_capabilities")

    def _read(self):
        line = self.stream.readline()
        if not line:
            raise RuntimeError("QMP connection closed")
        return json.loads(line)

    def command(self, execute, arguments=None):
        payload = {"execute": execute}
        if arguments is not None:
            payload["arguments"] = arguments
        self.stream.write((json.dumps(payload) + "\n").encode())
        while True:
            response = self._read()
            if "error" in response:
                raise RuntimeError(f"QMP command failed: {response['error']}")
            if "return" in response:
                return response["return"]

    def hmp(self, command_line):
        return self.command("human-monitor-command", {"command-line": command_line})

    def sendkey(self, keys):
        self.hmp("sendkey " + keys)

    def screendump(self, path):
        self.command("screendump", {"filename": str(path)})

    def close(self):
        try:
            self.stream.close()
        finally:
            self.sock.close()


class SerialClient:
    def __init__(self, port, timeout=30):
        deadline = time.time() + timeout
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", port), timeout=2)
                break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.2)
        self.sock.setblocking(False)
        self.buffer = bytearray()
        self.transcript = bytearray()

    def _read_once(self, timeout):
        readable, _, _ = select.select([self.sock], [], [], timeout)
        if not readable:
            return False
        data = self.sock.recv(65536)
        if not data:
            raise RuntimeError("Serial connection closed")
        self.transcript.extend(data)
        self.buffer.extend(data)
        if len(self.buffer) > 1_000_000:
            del self.buffer[:-1_000_000]
        return True

    def read_until(self, needle, timeout):
        if isinstance(needle, str):
            needle = needle.encode()
        deadline = time.time() + timeout
        while time.time() < deadline:
            if needle in self.buffer:
                return bytes(self.buffer)
            if not self._read_once(min(1, max(0.1, deadline - time.time()))):
                continue
        raise TimeoutError(f"Timed out waiting for serial marker: {needle!r}")

    def read_for(self, seconds):
        deadline = time.time() + seconds
        while time.time() < deadline:
            self._read_once(min(1, max(0.1, deadline - time.time())))

    def send_line(self, text):
        self.sock.sendall(text.encode() + b"\n")

    def clear_buffer(self):
        self.buffer.clear()

    def close(self):
        self.sock.close()


def convert_screenshot(ppm):
    png = ppm.with_suffix(".png")
    run(["convert", str(ppm), str(png)])
    return png


def guest_script(serial, script, timeout=600):
    payload = base64.b64encode(script.encode()).decode()
    serial.clear_buffer()
    serial.send_line(f"printf %s {payload} | base64 -d | /bin/bash")
    return serial.read_until("__BYLX_SCRIPT_END__", timeout=timeout)


def login_serial(serial):
    serial.read_until("login:", timeout=900)
    serial.send_line("user")
    serial.read_until("Password:", timeout=60)
    serial.send_line("live")
    serial.read_until("Welcome to fish", timeout=300)
    serial.send_line("printf '%s%s\\n' '__BYLX_LOGIN_' 'READY__'")
    serial.read_until("__BYLX_LOGIN_READY__", timeout=60)


def qmp_type(client, text):
    key_names = {" ": "spc", "-": "minus", "_": "underscore"}
    for char in text:
        client.sendkey(key_names.get(char, char))
        time.sleep(0.12)


def graphical_login(qmp):
    qmp.sendkey("ctrl-alt-f7")
    time.sleep(1)
    qmp.sendkey("ctrl-a")
    qmp_type(qmp, "user")
    qmp.sendkey("tab")
    time.sleep(0.5)
    qmp_type(qmp, "live")
    qmp.sendkey("ret")


CHECK_SCRIPT = r'''set -u
echo __BYLX_CHECK_BEGIN__
getent passwd user | cut -d: -f1,7
fish --version
fish -c 'echo __BYLX_FISH_OK__'
dpkg-query -W -f='${Package} ${Status} ${Version}\n' xlibre xserver-xlibre-core xfce4 fish calamares nvidia-driver nvidia-kernel-dkms
command -v Xorg startxfce4 calamares
for svc in lightdm NetworkManager cups bluetooth; do
    printf 'SERVICE_ACTIVE_%s=' "$svc"; systemctl is-active "$svc" || true
    printf 'SERVICE_ENABLED_%s=' "$svc"; systemctl is-enabled "$svc" || true
done
printf '%s\n' '---XSESSIONS---'
find /usr/share/xsessions -maxdepth 1 -type f -printf '%f\n' | sort
printf '%s\n' '---WAYLAND_SESSIONS---'
find /usr/share/wayland-sessions -maxdepth 1 -type f -printf '%f\n' 2>/dev/null | sort
if dpkg-query -W -f='${Status}' xserver-xorg-core 2>/dev/null | grep -q 'install ok installed'; then echo XSERVER_XORG_CORE_PRESENT; else echo XSERVER_XORG_CORE_ABSENT; fi
grep -E 'greeter-session=lightdm-gtk-greeter|user-session=xfce' /etc/lightdm/lightdm.conf.d/50-bylx.conf || true
if grep -R -q 'Calamares.Companion' /usr/share/calamares/branding/bylx; then echo CALAMARES_QML_BAD_IMPORT; else echo CALAMARES_QML_IMPORT_OK; fi
grep PRETTY_NAME /etc/os-release
printf '%s\n' '---LIGHTDM-STATUS---'
systemctl status lightdm --no-pager -l || true
printf '%s\n' '---LIGHTDM-JOURNAL---'
sudo -n journalctl -u lightdm -b --no-pager -n 160 || true
printf '%s\n' '---XORG-LOG---'
sudo -n tail -n 200 /var/log/Xorg.0.log 2>/dev/null || true
printf '%s\n' '---LIGHTDM-LOGS---'
sudo -n find /var/log/lightdm -maxdepth 1 -type f -print -exec tail -n 120 {} \; 2>/dev/null || true
printf '%s\n' '---BYLX-TOOLS---'
dpkg-query -W -f='${Package} ${Status} ${Version}\n' fastfetch mc btop brave-origin plymouth
command -v fastfetch mc btop brave-origin-stable
test -f /usr/share/mc/skins/bylx.ini && echo MC_SKIN_PRESENT || echo MC_SKIN_MISSING
test -f /etc/mc/mc.ini && echo MC_INI_PRESENT || echo MC_INI_MISSING
test -f /usr/share/btop/themes/bylx.theme && echo BTOP_THEME_PRESENT || echo BTOP_THEME_MISSING
test -f /usr/share/themes/ByLX/gtk-3.0/gtk.css && echo BYLX_GTK3_THEME_PRESENT || echo BYLX_GTK3_THEME_MISSING
test -f /usr/share/themes/ByLX/gtk-2.0/gtkrc && echo BYLX_GTK2_THEME_PRESENT || echo BYLX_GTK2_THEME_MISSING
test -f /usr/share/themes/ByLX/xfwm4/themerc && echo BYLX_XFWM4_THEME_PRESENT || echo BYLX_XFWM4_THEME_MISSING
if fc-match "JetBrains Mono" 2>/dev/null | grep -qi jetbrains; then echo TERMINAL_FONT_OK; else echo TERMINAL_FONT_MISSING; fi
test -f /usr/share/bylx/fastfetch/config.jsonc && echo FASTFETCH_CONFIG_PRESENT || echo FASTFETCH_CONFIG_MISSING
test -f /usr/share/bylx/bylx-logo.txt && echo FASTFETCH_LOGO_PRESENT || echo FASTFETCH_LOGO_MISSING
if fastfetch --config /usr/share/bylx/fastfetch/config.jsonc >/dev/null 2>&1; then echo FASTFETCH_RUN_OK; else echo FASTFETCH_RUN_FAILED; fi
test -f /usr/share/applications/brave-origin.desktop && echo BRAVE_DESKTOP_PRESENT || echo BRAVE_DESKTOP_MISSING
test -f /etc/apt/sources.list.d/bylx-brave.list && echo BRAVE_SOURCE_PRESENT || echo BRAVE_SOURCE_MISSING
test -f /usr/share/keyrings/brave-browser-archive-keyring.gpg && echo BRAVE_KEYRING_PRESENT || echo BRAVE_KEYRING_MISSING
if sudo -n apt-get update --print-uris >/dev/null 2>&1; then echo APT_SOURCES_OK; else echo APT_SOURCES_BROKEN; fi
if dpkg-query -W -f='${Status}' brave-browser 2>/dev/null | grep -q 'install ok installed'; then echo BRAVE_STANDARD_INSTALLED; else echo BRAVE_STANDARD_ABSENT; fi
printf '%s\n' '---PLYMOUTH---'
if plymouth-set-default-theme >/dev/null 2>&1; then echo PLYMOUTH_CMD_OK; else echo PLYMOUTH_CMD_UNAVAILABLE; fi
# Diagnostic only, never required: plymouth-set-default-theme runs under
# `set -e` and first calls `plymouth --get-splash-plugin-path`, which fails in
# an unprivileged live session without a running plymouthd. The theme itself
# is recorded in /etc/plymouth/plymouthd.conf, which the script treats as its
# source of truth, so the check below reads that file instead of the command.
active_theme=$(plymouth-set-default-theme 2>/dev/null || true)
if [ -z "$active_theme" ]; then
    active_theme=$(sed -n 's/^[[:blank:]]*Theme[[:blank:]]*=[[:blank:]]*//p' /etc/plymouth/plymouthd.conf 2>/dev/null | head -n 1)
fi
if [ -z "$active_theme" ]; then
    active_theme=none
fi
printf 'PLYMOUTH_ACTIVE_THEME=%s\n' "$active_theme"
grep -E '^Theme=' /etc/plymouth/plymouthd.conf || true
test -f /usr/share/plymouth/themes/bylx/bylx.plymouth && echo PLYMOUTH_THEME_FILE_PRESENT || echo PLYMOUTH_THEME_FILE_MISSING
test -f /usr/share/plymouth/themes/bylx/bylx.script && echo PLYMOUTH_SCRIPT_PRESENT || echo PLYMOUTH_SCRIPT_MISSING
test -f /usr/share/plymouth/themes/bylx/logo.png && echo PLYMOUTH_LOGO_PRESENT || echo PLYMOUTH_LOGO_MISSING
echo __BYLX_SCRIPT_END__
'''

GREETER_SCRIPT = r'''for i in $(seq 1 150); do
    if systemctl is-active --quiet lightdm && pgrep -u lightdm -f lightdm-gtk-greeter >/dev/null; then
        echo __BYLX_GREETER_READY__
        echo __BYLX_SCRIPT_END__
        exit 0
    fi
    sleep 1
done
echo __BYLX_GREETER_WAIT__
echo __BYLX_SCRIPT_END__'''

XFCE_SCRIPT = r'''ready=0
props=""
if pgrep -u user -x xfce4-session >/dev/null && pgrep -u user -x xfwm4 >/dev/null && pgrep -u user -x xfce4-panel >/dev/null; then
    for sid in $(loginctl list-sessions --no-legend | awk '$3=="user" {print $1}'); do
        candidate=$(loginctl show-session "$sid" -p Type -p Class -p Desktop -p State 2>/dev/null || true)
        if printf '%s\n' "$candidate" | grep -q '^Type=x11' && printf '%s\n' "$candidate" | grep -q '^Desktop=xfce' && printf '%s\n' "$candidate" | grep -q '^State=active'; then
            ready=1
            props="$candidate"
            break
        fi
    done
fi
if [ "$ready" -eq 1 ]; then
    echo __BYLX_XFCE_READY__
    printf '%s\n' "$props"
    # A serial login does not export the session bus, so take it from the
    # graphical session itself; without it xfconf-query cannot answer.
    session_pid=$(pgrep -u user -x xfce4-session | head -1)
    if [ -n "$session_pid" ] && [ -r "/proc/$session_pid/environ" ]; then
        session_env=$(tr '\0' '\n' < "/proc/$session_pid/environ")
        bus=$(printf '%s\n' "$session_env" | sed -n 's/^DBUS_SESSION_BUS_ADDRESS=//p' | head -1)
        runtime=$(printf '%s\n' "$session_env" | sed -n 's/^XDG_RUNTIME_DIR=//p' | head -1)
        [ -n "$bus" ] && export DBUS_SESSION_BUS_ADDRESS="$bus"
        [ -n "$runtime" ] && export XDG_RUNTIME_DIR="$runtime"
    fi
    if [ -z "${DBUS_SESSION_BUS_ADDRESS:-}" ] && [ -n "${XDG_RUNTIME_DIR:-}" ]; then
        export DBUS_SESSION_BUS_ADDRESS="unix:path=${XDG_RUNTIME_DIR}/bus"
    fi
    term_mode=$(xfconf-query -c xfce4-terminal -p /background-mode 2>/dev/null || echo missing)
    term_alpha=$(xfconf-query -c xfce4-terminal -p /background-darkness 2>/dev/null || echo missing)
    compositing=$(xfconf-query -c xfwm4 -p /general/use_compositing 2>/dev/null || echo missing)
    gtk_theme=$(xfconf-query -c xsettings -p /Net/ThemeName 2>/dev/null || echo missing)
    wm_theme=$(xfconf-query -c xfwm4 -p /general/theme 2>/dev/null || echo missing)
    printf 'TERMINAL_BACKGROUND_MODE=%s\n' "$term_mode"
    printf 'TERMINAL_BACKGROUND_DARKNESS=%s\n' "$term_alpha"
    printf 'XFWM4_USE_COMPOSITING=%s\n' "$compositing"
    printf 'GTK_THEME_NAME=%s\n' "$gtk_theme"
    printf 'XFWM4_THEME=%s\n' "$wm_theme"
    marker="${XDG_CONFIG_HOME:-$HOME/.config}/bylx-wallpaper-initialized"
    if [ -f "$marker" ]; then
        echo __BYLX_WALLPAPER_READY__
    else
        echo __BYLX_WALLPAPER_WAIT__
    fi
    desktop=$(xdg-user-dir DESKTOP 2>/dev/null || true)
    if [ -z "$desktop" ]; then
        desktop="$HOME/Desktop"
    fi
    if [ -x "$desktop/calamares-install-debian.desktop" ]; then
        echo __BYLX_INSTALLER_ICON_READY__
    else
        echo __BYLX_INSTALLER_ICON_WAIT__
    fi
else
    echo __BYLX_XFCE_WAIT__
fi
echo __BYLX_SCRIPT_END__'''


def assert_check_output(output):
    required = [
        "user:/usr/bin/fish",
        "__BYLX_FISH_OK__",
        "xlibre install ok installed ",
        "xserver-xlibre-core install ok installed ",
        "xfce4 install ok installed ",
        "fish install ok installed ",
        "calamares install ok installed ",
        "nvidia-driver install ok installed ",
        "nvidia-kernel-dkms install ok installed ",
        "/usr/bin/Xorg",
        "/usr/bin/startxfce4",
        "/usr/bin/calamares",
        "SERVICE_ACTIVE_lightdm=active",
        "SERVICE_ACTIVE_NetworkManager=active",
        "SERVICE_ACTIVE_cups=active",
        "SERVICE_ENABLED_lightdm=enabled",
        "SERVICE_ENABLED_NetworkManager=enabled",
        "SERVICE_ENABLED_cups=enabled",
        "SERVICE_ENABLED_bluetooth=enabled",
        "xfce.desktop",
        "XSERVER_XORG_CORE_ABSENT",
        "greeter-session=lightdm-gtk-greeter",
        "user-session=xfce",
        "CALAMARES_QML_IMPORT_OK",
        'PRETTY_NAME="ByLX 13"',
        "fastfetch install ok installed ",
        "mc install ok installed ",
        "btop install ok installed ",
        "brave-origin install ok installed ",
        "plymouth install ok installed ",
        "/usr/bin/fastfetch",
        "/usr/bin/mc",
        "/usr/bin/btop",
        "/usr/bin/brave-origin-stable",
        "MC_SKIN_PRESENT",
        "MC_INI_PRESENT",
        "BTOP_THEME_PRESENT",
        "BYLX_GTK3_THEME_PRESENT",
        "BYLX_GTK2_THEME_PRESENT",
        "BYLX_XFWM4_THEME_PRESENT",
        "TERMINAL_FONT_OK",
        "FASTFETCH_CONFIG_PRESENT",
        "FASTFETCH_LOGO_PRESENT",
        "FASTFETCH_RUN_OK",
        "BRAVE_DESKTOP_PRESENT",
        "BRAVE_SOURCE_PRESENT",
        "BRAVE_KEYRING_PRESENT",
        "APT_SOURCES_OK",
        "BRAVE_STANDARD_ABSENT",
        "PLYMOUTH_LOGO_PRESENT",
        "PLYMOUTH_SCRIPT_PRESENT",
        "PLYMOUTH_THEME_FILE_PRESENT",
        "PLYMOUTH_ACTIVE_THEME=bylx",
    ]
    missing = [item for item in required if item not in output]
    if missing:
        raise RuntimeError("Live component validation failed; missing: " + ", ".join(missing))
    if not re.search(r"fish, version 4\.", output):
        raise RuntimeError("Fish 4.x was not reported")
    if "XLIBRE_BINARY_MISSING" in output:
        raise RuntimeError("XLibre binary is missing")
    if "XSERVER_XORG_CORE_PRESENT" in output:
        raise RuntimeError("xserver-xorg-core is installed")
    if "CALAMARES_QML_BAD_IMPORT" in output:
        raise RuntimeError("Calamares branding still imports Calamares.Companion")
    wayland = output.split("---WAYLAND_SESSIONS---", 1)[1].split("XSERVER_XORG_CORE_", 1)[0]
    if any(line.strip() for line in wayland.splitlines()):
        raise RuntimeError("Unexpected Wayland session remains")


def assert_terminal_transparency(state):
    """The ByLX terminal must be transparent with compositing enabled."""
    for expected in ("TERMINAL_BACKGROUND_MODE=2", "XFWM4_USE_COMPOSITING=true"):
        if expected not in state:
            raise RuntimeError(f"XFCE session is missing {expected}")
    match = re.search(r"TERMINAL_BACKGROUND_DARKNESS=(\S+)", state)
    if not match:
        raise RuntimeError("XFCE session did not report the terminal background alpha")
    try:
        alpha = float(match.group(1))
    except ValueError:
        raise RuntimeError(f"Terminal background alpha is not a number: {match.group(1)}")
    if abs(alpha - TERMINAL_ALPHA) > 1e-6:
        raise RuntimeError(
            f"Terminal background alpha is {alpha}, expected {TERMINAL_ALPHA}"
        )


def assert_bylx_theme(state):
    """The session must actually use the ByLX GTK and xfwm4 themes."""
    for expected in ("GTK_THEME_NAME=ByLX", "XFWM4_THEME=ByLX"):
        if expected not in state:
            raise RuntimeError(f"XFCE session is missing {expected}")


def capture(qmp, path):
    qmp.screendump(str(path))
    deadline = time.time() + 10
    while time.time() < deadline:
        if path.is_file() and path.stat().st_size > 0:
            return convert_screenshot(path)
        time.sleep(0.1)
    raise RuntimeError(f"QEMU did not produce screenshot: {path}")


def screenshot_stats(path):
    output = run([
        "convert", str(path), "-format", "%[fx:mean] %[fx:standard_deviation]", "info:",
    ]).stdout
    mean, standard_deviation = (float(value) for value in output.split())
    return mean, standard_deviation


def validate_screenshot(path, label):
    mean, standard_deviation = screenshot_stats(path)
    minimum_mean = 0.03 if label == "Desktop" else 0.01
    if mean < minimum_mean or standard_deviation < 0.01:
        raise RuntimeError(
            f"{label} screenshot is blank or lacks detail "
            f"(mean={mean:.6f}, std={standard_deviation:.6f})"
        )
    return mean, standard_deviation


def validate_screenshot_change(greeter, desktop):
    validate_screenshot(greeter, "Greeter")
    validate_screenshot(desktop, "Desktop")
    difference = float(run([
        "convert", str(greeter), str(desktop), "-compose", "difference",
        "-composite", "-format", "%[fx:mean]", "info:",
    ]).stdout)
    if difference < 0.01:
        raise RuntimeError("Desktop screenshot is unchanged from the greeter")


def capture_desktop(qmp, mode_dir):
    qmp.sendkey("ctrl-alt-f7")
    time.sleep(1)
    qmp.sendkey("shift")
    last_stats = (0.0, 0.0)
    for _ in range(6):
        time.sleep(5)
        desktop = capture(qmp, mode_dir / "desktop.ppm")
        last_stats = screenshot_stats(desktop)
        if last_stats[0] >= 0.03 and last_stats[1] >= 0.01:
            return desktop
    raise RuntimeError(
        "Desktop screenshot remained blank after waking the graphical VT "
        f"(mean={last_stats[0]:.6f}, std={last_stats[1]:.6f})"
    )


def capture_terminal(qmp, serial, mode_dir):
    """Open a terminal through the app finder and capture it over the wallpaper.

    Best effort: a missing Alt+F2 binding must not fail the whole smoke test,
    so the absence of a terminal process is reported, not raised.
    """
    for _attempt in range(2):
        qmp.sendkey("alt-f2")
        time.sleep(3)
        qmp_type(qmp, "xfce4-terminal")
        time.sleep(1)
        qmp.sendkey("ret")
        time.sleep(10)
        state = guest_script(
            serial,
            "pgrep -u user -f xfce4-terminal >/dev/null "
            "&& echo __BYLX_TERMINAL_RUNNING__ || echo __BYLX_TERMINAL_MISSING__; "
            "echo __BYLX_SCRIPT_END__",
            timeout=30,
        ).decode(errors="replace")
        if "__BYLX_TERMINAL_RUNNING__" in state:
            shot = capture(qmp, mode_dir / "terminal.ppm")
            validate_screenshot(shot, "Terminal")
            return shot
        qmp.sendkey("esc")
        time.sleep(1)
    print("warning: no terminal window appeared; terminal screenshot skipped", flush=True)
    return None


def run_mode(mode, iso, work, ovmf_code, ovmf_vars, timeout, desktop_wait):
    mode_dir = work / mode
    mode_dir.mkdir(parents=True, exist_ok=True)
    for name in (
        "serial.log", "qemu.log", "boot.ppm", "boot.png", "greeter.ppm",
        "greeter.png", "desktop.ppm", "desktop.png", "component-checks.txt",
        "sessions.txt", "terminal.ppm", "terminal.png", "OVMF_VARS.fd",
    ):
        try:
            (mode_dir / name).unlink()
        except FileNotFoundError:
            pass

    qmp_port = free_port()
    serial_port = free_port()
    command = [
        "qemu-system-x86_64",
        "-accel", "tcg",
        "-machine", "q35,vmport=off",
        "-cpu", "max",
        "-smp", "4",
        "-m", "4096",
        "-cdrom", str(iso),
        "-boot", "d",
        "-display", "none",
        "-vga", "std",
        "-qmp", f"tcp:127.0.0.1:{qmp_port},server=on,wait=off",
        "-serial", f"tcp:127.0.0.1:{serial_port},server=on,wait=off",
        "-no-reboot",
    ]
    if mode == "uefi":
        vars_file = mode_dir / "OVMF_VARS.fd"
        shutil.copyfile(ovmf_vars, vars_file)
        command.extend([
            "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={ovmf_code}",
            "-drive", f"if=pflash,format=raw,unit=1,file={vars_file}",
        ])

    qmp = None
    serial = None
    result = {"mode": mode}
    with (mode_dir / "qemu.log").open("wb") as qemu_log:
        proc = subprocess.Popen(command, stdout=qemu_log, stderr=subprocess.STDOUT)
        try:
            qmp = QMPClient(qmp_port)
            serial = SerialClient(serial_port)

            deadline = time.time() + timeout
            next_key = time.time() + 20
            while time.time() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"QEMU exited before login with status {proc.returncode}")
                if time.time() >= next_key:
                    qmp.sendkey("ret")
                    next_key = time.time() + 15
                try:
                    serial.read_until("login:", timeout=10)
                    break
                except TimeoutError:
                    continue
            else:
                raise TimeoutError(f"{mode} boot did not reach a login prompt")

            result["boot_screenshot"] = str(capture(qmp, mode_dir / "boot.ppm"))
            login_serial(serial)
            checks = guest_script(serial, CHECK_SCRIPT).decode(errors="replace")
            (mode_dir / "component-checks.txt").write_text(checks)
            assert_check_output(checks)

            xfce_ready = 0
            xfce_seen = 0
            deadline = time.time() + min(desktop_wait, 180)
            while time.time() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"QEMU exited before XFCE started with status {proc.returncode}")
                state = guest_script(serial, XFCE_SCRIPT, timeout=30).decode(errors="replace")
                if "__BYLX_XFCE_READY__" in state:
                    for expected in ("Type=x11", "Desktop=xfce", "State=active"):
                        if expected not in state:
                            raise RuntimeError(f"XFCE session is missing {expected}")
                    assert_terminal_transparency(state)
                    assert_bylx_theme(state)
                    xfce_seen = 1
                    if "__BYLX_WALLPAPER_READY__" in state and "__BYLX_INSTALLER_ICON_READY__" in state:
                        xfce_ready = 1
                        break
                time.sleep(5)

            if xfce_seen and not xfce_ready:
                raise TimeoutError(f"{mode} XFCE started but the ByLX wallpaper or installer icon did not initialize")
            if xfce_ready == 0:
                greeter_state = guest_script(serial, GREETER_SCRIPT, timeout=180).decode(errors="replace")
                if "__BYLX_GREETER_READY__" not in greeter_state:
                    raise RuntimeError("Neither XFCE nor the LightDM GTK greeter became ready")
                result["greeter_screenshot"] = str(capture(qmp, mode_dir / "greeter.ppm"))
                graphical_login(qmp)

                deadline = time.time() + desktop_wait
                while time.time() < deadline:
                    if proc.poll() is not None:
                        raise RuntimeError(f"QEMU exited before XFCE started with status {proc.returncode}")
                    state = guest_script(serial, XFCE_SCRIPT, timeout=30).decode(errors="replace")
                    if "__BYLX_XFCE_READY__" in state:
                        for expected in ("Type=x11", "Desktop=xfce", "State=active"):
                            if expected not in state:
                                raise RuntimeError(f"XFCE session is missing {expected}")
                        assert_terminal_transparency(state)
                        assert_bylx_theme(state)
                        if "__BYLX_WALLPAPER_READY__" in state and "__BYLX_INSTALLER_ICON_READY__" in state:
                            xfce_ready = 1
                            break
                    time.sleep(5)
                else:
                    raise TimeoutError(f"{mode} live session did not start XFCE with the ByLX wallpaper")

            result["desktop_screenshot"] = str(capture_desktop(qmp, mode_dir))
            if (mode_dir / "greeter.png").exists():
                validate_screenshot_change(mode_dir / "greeter.png", mode_dir / "desktop.png")
            else:
                validate_screenshot(mode_dir / "desktop.png", "Desktop")
            terminal = capture_terminal(qmp, serial, mode_dir)
            if terminal is not None:
                result["terminal_screenshot"] = str(terminal)
            sessions = guest_script(
                serial,
                "loginctl list-sessions --no-legend; echo __BYLX_SCRIPT_END__",
                timeout=30,
            ).decode(errors="replace")
            (mode_dir / "sessions.txt").write_text(sessions)
            if "user" not in sessions:
                raise RuntimeError("No live-user session was reported by loginctl")
            result["serial_log"] = str(mode_dir / "serial.log")
            result["qemu_log"] = str(mode_dir / "qemu.log")
            result["status"] = "passed"
            return result
        finally:
            if serial is not None:
                try:
                    (mode_dir / "serial.log").write_bytes(serial.transcript)
                finally:
                    serial.close()
            if qmp is not None:
                try:
                    qmp.close()
                except OSError:
                    pass
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def parse_args():
    parser = argparse.ArgumentParser(description="Strict ByLX BIOS/UEFI smoke validation")
    parser.add_argument("iso", nargs="?", default=str(ROOT / "out" / "ByLX-13-amd64.iso"))
    parser.add_argument("--work", default=os.environ.get("BYLX_SMOKE_DIR", str(ROOT / "out" / "smoke")))
    parser.add_argument("--timeout", type=int, default=int(os.environ.get("BYLX_SMOKE_TIMEOUT", "1800")))
    parser.add_argument("--desktop-wait", type=int, default=int(os.environ.get("BYLX_SMOKE_DESKTOP_WAIT", "600")))
    parser.add_argument("--mode", choices=("both", "bios", "uefi"), default="both")
    parser.add_argument("--metadata-only", action="store_true")
    return parser.parse_args()


def _signal_handler(signum, _frame):
    raise KeyboardInterrupt(f"Received signal {signum}")


def main():
    signal.signal(signal.SIGTERM, _signal_handler)
    signal.signal(signal.SIGINT, _signal_handler)

    args = parse_args()
    iso = Path(args.iso).resolve()
    if not iso.is_file():
        raise SystemExit(f"ISO not found: {iso}")
    work = Path(args.work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    report_path = work / "smoke-report.json"
    try:
        report_path.unlink()
    except FileNotFoundError:
        pass

    results = []
    metadata = {}
    initrd = {}
    try:
        metadata = validate_metadata(iso, work)
        print("ISO metadata validation passed:", ", ".join(sorted(metadata)))
        initrd = validate_initrd(iso, work)
        print("ISO initrd validation passed:", ", ".join(sorted(initrd)))
        if args.metadata_only:
            return

        modes = ("bios", "uefi") if args.mode == "both" else (args.mode,)
        ovmf_code, ovmf_vars = find_ovmf() if "uefi" in modes else (None, None)
        for mode in modes:
            print(f"== {mode.upper()} strict smoke test ==", flush=True)
            results.append(run_mode(mode, iso, work, ovmf_code, ovmf_vars, args.timeout, args.desktop_wait))
            print(f"{mode} strict smoke test passed", flush=True)

        report = {
            "status": "passed",
            "iso": str(iso),
            "metadata": metadata,
            "initrd": initrd,
            "results": results,
        }
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        print("Strict smoke tests completed")
    except BaseException as exc:
        report = {
            "status": "failed",
            "iso": str(iso),
            "error": f"{type(exc).__name__}: {exc}",
            "metadata": metadata,
            "initrd": initrd,
            "results": results,
        }
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        raise


if __name__ == "__main__":
    main()
