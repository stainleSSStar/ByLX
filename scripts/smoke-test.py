#!/usr/bin/env python3
import argparse
import base64
import json
import os
import re
import select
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
        "gpt": "GPT" in system_area,
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise RuntimeError("ISO metadata validation failed: " + ", ".join(failed))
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


def guest_script(serial, script, timeout=180):
    payload = base64.b64encode(script.encode()).decode()
    serial.clear_buffer()
    serial.send_line(f"printf %s {payload} | base64 -d | /bin/bash")
    return serial.read_until("__BYLX_SCRIPT_END__", timeout=timeout)


def login_serial(serial):
    serial.read_until("login:", timeout=600)
    serial.send_line("user")
    serial.read_until("Password:", timeout=30)
    serial.send_line("live")
    time.sleep(2)
    for _ in range(3):
        serial.clear_buffer()
        serial.send_line("echo __BYLX_LOGIN_\"\"READY__")
        try:
            serial.read_until("__BYLX_LOGIN_READY__", timeout=20)
            return
        except TimeoutError:
            time.sleep(2)
    raise RuntimeError("Live serial login did not reach a shell")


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
id
getent passwd user
printf 'SHELL_LINE='; getent passwd user | cut -d: -f7
command -v fish
fish --version
fish -c 'echo __BYLX_FISH_OK__'
for pkg in xlibre xserver-xlibre-core xfce4 fish calamares nvidia-driver nvidia-kernel-dkms; do
    status=$(dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null || true)
    version=$(dpkg-query -W -f='${Version}' "$pkg" 2>/dev/null || true)
    printf 'PACKAGE_STATUS=%s=%s=%s\n' "$pkg" "$status" "$version"
done
if command -v Xlibre >/dev/null 2>&1; then Xlibre -version 2>&1 | head -n 2; else echo XLIBRE_BINARY_MISSING; fi
command -v startxfce4
command -v calamares
systemctl is-active lightdm NetworkManager cups bluetooth
systemctl is-enabled lightdm NetworkManager cups bluetooth
printf '%s\n' '---XSESSIONS---'
find /usr/share/xsessions -maxdepth 1 -type f -printf '%f\n' | sort
printf '%s\n' '---WAYLAND_SESSIONS---'
find /usr/share/wayland-sessions -maxdepth 1 -type f -printf '%f\n' 2>/dev/null | sort
if dpkg-query -W -f='${Status}' xserver-xorg-core 2>/dev/null | grep -q 'install ok installed'; then echo XSERVER_XORG_CORE_PRESENT; else echo XSERVER_XORG_CORE_ABSENT; fi
lightdm --show-config 2>/dev/null | grep -E 'greeter-session=lightdm-gtk-greeter|user-session=xfce' || true
if grep -R -q 'Calamares.Companion' /usr/share/calamares/branding/bylx; then echo CALAMARES_QML_BAD_IMPORT; else echo CALAMARES_QML_IMPORT_OK; fi
cat /etc/os-release
echo __BYLX_CHECK_END__
'''

GREETER_SCRIPT = r'''for i in $(seq 1 60); do
    if pgrep -u lightdm -f lightdm-gtk-greeter >/dev/null; then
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
else
    echo __BYLX_XFCE_WAIT__
fi
echo __BYLX_SCRIPT_END__'''


def assert_check_output(output):
    required = [
        "SHELL_LINE=/usr/bin/fish",
        "__BYLX_FISH_OK__",
        "PACKAGE_STATUS=xlibre=install ok installed=",
        "PACKAGE_STATUS=xserver-xlibre-core=install ok installed=",
        "PACKAGE_STATUS=xfce4=install ok installed=",
        "PACKAGE_STATUS=fish=install ok installed=",
        "PACKAGE_STATUS=calamares=install ok installed=",
        "PACKAGE_STATUS=nvidia-driver=install ok installed=",
        "PACKAGE_STATUS=nvidia-kernel-dkms=install ok installed=",
        "/usr/bin/startxfce4",
        "/usr/bin/calamares",
        "active",
        "enabled",
        "xfce.desktop",
        "XSERVER_XORG_CORE_ABSENT",
        "greeter-session=lightdm-gtk-greeter",
        "user-session=xfce",
        "CALAMARES_QML_IMPORT_OK",
        'PRETTY_NAME="ByLX 13"',
    ]
    missing = [item for item in required if item not in output]
    if missing:
        raise RuntimeError("Live component validation failed; missing: " + ", ".join(missing))
    if not re.search(r"fish, version 4\.", output):
        raise RuntimeError("Fish 4.x was not reported")
    if len(re.findall(r"(?m)^active$", output)) < 4:
        raise RuntimeError("Not all required services are active")
    if len(re.findall(r"(?m)^enabled$", output)) < 4:
        raise RuntimeError("Not all required services are enabled")
    if "XLIBRE_BINARY_MISSING" in output:
        raise RuntimeError("XLibre binary is missing")
    if "XSERVER_XORG_CORE_PRESENT" in output:
        raise RuntimeError("xserver-xorg-core is installed")
    if "CALAMARES_QML_BAD_IMPORT" in output:
        raise RuntimeError("Calamares branding still imports Calamares.Companion")
    wayland = output.split("---WAYLAND_SESSIONS---", 1)[1].split("XSERVER_XORG_CORE_", 1)[0]
    if any(line.strip() for line in wayland.splitlines()):
        raise RuntimeError("Unexpected Wayland session remains")


def capture(qmp, path):
    qmp.screendump(str(path))
    deadline = time.time() + 10
    while time.time() < deadline:
        if path.is_file() and path.stat().st_size > 0:
            return convert_screenshot(path)
        time.sleep(0.1)
    raise RuntimeError(f"QEMU did not produce screenshot: {path}")


def validate_screenshot_change(greeter, desktop):
    greeter_mean = float(run(["convert", str(greeter), "-format", "%[fx:mean]", "info:"]).stdout)
    desktop_mean = float(run(["convert", str(desktop), "-format", "%[fx:mean]", "info:"]).stdout)
    difference = float(run([
        "convert", str(greeter), str(desktop), "-compose", "difference",
        "-composite", "-format", "%[fx:mean]", "info:",
    ]).stdout)
    if greeter_mean < 0.004 or desktop_mean < 0.004:
        raise RuntimeError("Greeter or desktop screenshot is blank")
    if difference < 0.01:
        raise RuntimeError("Desktop screenshot is unchanged from the greeter")


def run_mode(mode, iso, work, ovmf_code, ovmf_vars, timeout, desktop_wait):
    mode_dir = work / mode
    mode_dir.mkdir(parents=True, exist_ok=True)
    for name in (
        "serial.log", "qemu.log", "boot.ppm", "boot.png", "greeter.ppm",
        "greeter.png", "desktop.ppm", "desktop.png", "component-checks.txt",
        "sessions.txt", "OVMF_VARS.fd",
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
            checks = guest_script(serial, CHECK_SCRIPT)
            (mode_dir / "component-checks.txt").write_text(checks)
            assert_check_output(checks)

            greeter_state = guest_script(serial, GREETER_SCRIPT, timeout=90)
            if "__BYLX_GREETER_READY__" not in greeter_state:
                raise RuntimeError("LightDM GTK greeter did not become ready")
            result["greeter_screenshot"] = str(capture(qmp, mode_dir / "greeter.ppm"))
            graphical_login(qmp)

            deadline = time.time() + desktop_wait
            while time.time() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"QEMU exited before XFCE started with status {proc.returncode}")
                state = guest_script(serial, XFCE_SCRIPT, timeout=30)
                if "__BYLX_XFCE_READY__" in state:
                    for expected in ("Type=x11", "Desktop=xfce", "State=active"):
                        if expected not in state:
                            raise RuntimeError(f"XFCE session is missing {expected}")
                    break
                time.sleep(5)
            else:
                raise TimeoutError(f"{mode} live session did not start XFCE")

            result["desktop_screenshot"] = str(capture(qmp, mode_dir / "desktop.ppm"))
            validate_screenshot_change(mode_dir / "greeter.png", mode_dir / "desktop.png")
            sessions = guest_script(
                serial,
                "loginctl list-sessions --no-legend; echo __BYLX_SCRIPT_END__",
                timeout=30,
            )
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
    parser.add_argument("--timeout", type=int, default=int(os.environ.get("BYLX_SMOKE_TIMEOUT", "600")))
    parser.add_argument("--desktop-wait", type=int, default=int(os.environ.get("BYLX_SMOKE_DESKTOP_WAIT", "300")))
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
    try:
        metadata = validate_metadata(iso, work)
        print("ISO metadata validation passed:", ", ".join(sorted(metadata)))
        if args.metadata_only:
            return

        modes = ("bios", "uefi") if args.mode == "both" else (args.mode,)
        ovmf_code, ovmf_vars = find_ovmf() if "uefi" in modes else (None, None)
        for mode in modes:
            print(f"== {mode.upper()} strict smoke test ==", flush=True)
            results.append(run_mode(mode, iso, work, ovmf_code, ovmf_vars, args.timeout, args.desktop_wait))
            print(f"{mode} strict smoke test passed", flush=True)

        report = {"status": "passed", "iso": str(iso), "metadata": metadata, "results": results}
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        print("Strict smoke tests completed")
    except BaseException as exc:
        report = {
            "status": "failed",
            "iso": str(iso),
            "error": f"{type(exc).__name__}: {exc}",
            "results": results,
        }
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        raise


if __name__ == "__main__":
    main()
