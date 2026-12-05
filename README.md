# ByLX

ByLX is an **amd64-only Debian 13 (Trixie) XFCE live and installable ISO**. It boots on BIOS and UEFI systems, uses XLibre for X11, and includes Calamares for installation.

The desktop combines Debian's broad firmware and open-driver support with NVIDIA proprietary driver packages. Fish is the default shell, and the visual identity uses cyan, magenta, and green accents on navy.

## Project links

- Source repository: <https://github.com/stainleSSStar/ByLX>
- [Build instructions](docs/BUILD.md)
- [System theme](docs/THEME.md)
- [Hardware testing checklist](docs/HARDWARE.md)
- [Wallpaper replacement](docs/WALLPAPERS.md)
- License: [MIT](LICENSE)

## What is included

- Debian 13 Trixie, `linux-image-amd64`, and live-boot/live-config
- XFCE with XLibre X11 and Fish
- BIOS and UEFI boot support in one hybrid ISO
- Debian non-free firmware and kernel-compatible NVIDIA driver packages from Trixie Backports
- Calamares installer
- ByLX Plymouth boot animation with a real boot-progress bar
- ByLX boot menu for BIOS (isolinux) and UEFI (GRUB): the ByLX splash, palette, and `ByLX 13 Live` entries replace the stock live-build menu
- ByLX system theme (GTK 2, GTK 3 and window decorations) in cyan, magenta, and green on navy, with translucent panels, menus, and tooltips — see [docs/THEME.md](docs/THEME.md)
- Semi-transparent XFCE terminal on Fish with the ByLX palette
- fastfetch with the ByLX logo, Midnight Commander with the ByLX skin, and btop with the ByLX theme
- Brave Origin from Brave's own APT repository; the standard Brave packages are pinned away
- Cyan, magenta, and green branding on navy
- Canonical wallpaper: `/usr/share/backgrounds/bylx/byLX-wallpaper.jpg`

## Build

The documented build entrypoint is `scripts/build-docker.sh`. It uses the native amd64 Dockerfile on amd64 hosts and automatically detects the Docker daemon architecture. On Apple Silicon, the verified workflow is an x86_64 Colima VM running under QEMU. See [docs/BUILD.md](docs/BUILD.md) for Docker and Colima commands.

Generated files are written to `out/`, including `ByLX-13-amd64.iso` and its checksum. The `out/` directory and ISO images are ignored by Git and must not be committed. Validate the final artifact with `./scripts/smoke-test.sh out/ByLX-13-amd64.iso`; see [docs/BUILD.md](docs/BUILD.md#validation) for validation and Colima cleanup instructions.

## Write the ISO to USB

**Warning:** writing an ISO to a USB device erases the target device. Back up any needed files and verify the exact disk identifier before continuing. On macOS, use `diskutil list` to identify the device, then substitute the correct number for `N`:

```sh
diskutil unmountDisk /dev/diskN
sudo dd if=out/ByLX-13-amd64.iso of=/dev/rdiskN bs=1m conv=sync
sudo diskutil eject /dev/diskN
```

Do not use a partition such as `/dev/diskNs1` as the destination.

## Known limitations

- **amd64 only:** 32-bit and ARM images are not provided.
- **Secure Boot:** the ISO is unsigned. Disable Secure Boot unless you have separately arranged signing and key enrollment.
- **Hardware coverage:** physical hardware cannot be fully tested for every firmware, GPU, Wi-Fi, printer, or peripheral combination. See the [test checklist](docs/HARDWARE.md).
- **NVIDIA:** the proprietary driver is included, but compatibility depends on the GPU generation, kernel, and vendor firmware.
- **APFS:** APFS support is experimental when enabled; do not rely on it for important data.
- **XLibre:** XLibre comes from a third-party APT repository, so its availability and regressions are outside Debian's and ByLX's direct control.
- **Brave Origin:** the browser and its updates come from Brave's APT repository, not from Debian. `brave-origin` installs `/usr/bin/brave-origin-stable`; the installed system keeps its own source entry at `/etc/apt/sources.list.d/bylx-brave.list`, installed by live-build from `config/archives/bylx-brave.list.binary`, because the package's `postinst` never adds one.

ByLX is an independent project and is not affiliated with the Debian, XFCE, XLibre, or NVIDIA projects.
