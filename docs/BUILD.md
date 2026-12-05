# Building ByLX

ByLX builds a Debian 13 (Trixie) amd64 hybrid ISO with BIOS and UEFI boot support. The build cleans live-build state, runs `lb config`, builds the image inside Docker, and copies the result to `out/`.

## Requirements

- Docker with amd64 container support
- On macOS: Docker CLI/plugin and Colima
- At least 6 CPUs, 12 GB RAM, and 200 GB free disk space for the Colima VM
- A trusted checkout of the ByLX source

Branding assets are committed files, not build outputs: the wallpaper, the logos, the Plymouth theme, the mc skin, and the btop theme are copied into the image by live-build from `config/includes.chroot/`. There is no branding render step.

The boot menu is branded separately. `config/includes.binary/` carries the splash images and colour files for both bootloaders (`isolinux/splash.png` at 640×480, `boot/grub/splash.png` at 800×600, `isolinux/stdmenu.cfg`, `boot/grub/live-theme/theme.txt`). live-build copies `includes.binary` after it has generated the bootloader configuration and skips its own `splash.svg` conversion when a `splash.png` is already present. `config/hooks/live/030-bylx-boot-branding.hook.binary` renames the generated menu entries, so the boot arguments stay in one place (`--bootappend-live` in `scripts/build.sh`). `tools/theme/make-boot-splash.sh` regenerates the two PNGs from the committed logo; the images are written with `-depth 8` because GRUB does not decode 16-bit PNG.

`--bootappend-live` also carries `plymouth.ignore-serial-consoles`. Without it Plymouth attaches to `ttyS0` and falls back to its text renderer, so the graphical splash never reaches the local display; the serial console keeps working.

Package mirrors: the build, the live image and the installed system use the Polish mirror `http://ftp.pl.debian.org/debian` for `trixie`, `trixie-updates` and `trixie-backports`. `debian-security` stays on `https://deb.debian.org/debian-security`, because no Polish mirror carries it. The main archive is served over plain HTTP: apt verifies the signed Release file and the package hashes, so integrity does not depend on the transport. `config/includes.chroot/usr/share/calamares/helpers/calamares-sources-final` writes the same mirrors into the installed system, so nothing has to be changed after installation.

`Dockerfile.amd64` is the native amd64 builder and the NVIDIA module prebuilder. `Dockerfile` is the arm64/QEMU live-build builder used on Apple Silicon. Both pin the Debian Trixie build environment and install live-build, bootloaders, QEMU, validation tools, Fish, and image utilities. `./scripts/build-docker.sh` is the host entrypoint: it builds the toolchain image, starts the container and copies artifacts back. `scripts/build.sh` performs the ISO build inside that container and refuses to run outside it.

## Docker on Linux

From the repository root:

```sh
./scripts/build-docker.sh
```

The script selects `Dockerfile.amd64`, builds the toolchain image, runs a privileged build container, and copies artifacts back to `out/`. Run it only on a trusted checkout.

## Docker with Colima on macOS

Colima supplies the Linux VM required by Docker on macOS. The verified Apple Silicon path is an **x86_64 Colima VM running under QEMU**. It is slower than a native build, but it avoids Rosetta failures in Debian maintainer scripts and NVIDIA DKMS compilation.

```sh
brew install colima lima-additional-guestagents
colima start bylx-amd64 --arch x86_64 --vm-type qemu --cpu 6 --memory 12 --disk 200
docker context use colima-bylx-amd64
./scripts/build-docker.sh
```

`scripts/build-docker.sh` detects the Docker daemon architecture and selects `Dockerfile.amd64` automatically when the daemon is x86_64. The build compiles NVIDIA DKMS inside the amd64 chroot and copies only `out/` back to the host. `BYLX_FORCE_PLATFORM=linux/amd64` remains available as an explicit override.

The arm64/Rosetta two-stage path is still present for experimentation, but the x86_64 Colima VM is the supported and tested macOS workflow. `scripts/prepare-rosetta-builder.sh` belongs to that experimental path and is not invoked by the supported workflow; it only runs when `BYLX_ROSETTA_CHROOT=1` is set explicitly.

## Output

The build writes these files to `out/`:

- `ByLX-13-amd64.iso`
- `ByLX-13-amd64.iso.sha256`
- `ByLX-13-amd64.packages.tsv`
- `ByLX-13-amd64.build-manifest.json`

Verify the ISO checksum with:

```sh
(cd out && sha256sum -c ByLX-13-amd64.iso.sha256)
```

`out/`, `binary/`, `cache/`, `chroot/`, `.build/`, and `logs/` are generated state. They are ignored by Git and must not be committed. ISO images must be handled separately from source.

## Validation

Run the strict BIOS and UEFI smoke test against the actual release ISO:

```sh
./scripts/smoke-test.sh out/ByLX-13-amd64.iso
```

The test verifies hybrid boot metadata, serial login, package/component state, the active XFCE X11 session, the ByLX wallpaper, the `Install ByLX` launcher, and non-blank desktop screenshots. It also checks the terminal tools (`fastfetch`, `mc`, `btop`, `brave-origin`), the Brave Origin APT source and keyring, the ByLX Plymouth theme inside the initramfs, the transparent terminal settings of the live session, and that the session actually runs the ByLX GTK and xfwm4 themes (see [docs/THEME.md](THEME.md)). Evidence is written to `out/smoke/`.

## Cleaning up Colima

Colima's data disk can grow substantially during a live-build. After preserving the files in `out/`, remove the build VM and its container runtime data:

```sh
colima stop bylx-amd64
colima delete -f -d bylx-amd64
```

This deletes the `bylx-amd64` VM, Docker images, containers, and build caches. It does not delete the host-side `out/` directory. If an orphaned disk remains under `~/.colima/_lima/_disks/`, confirm that it belongs to the deleted ByLX profile before removing that specific directory.

## Common issues

- **Loop-device or mount errors:** the build container must run privileged; `scripts/build-docker.sh` passes `--privileged` when it creates the container.
- **Apple Silicon emulation errors:** use the x86_64 Colima VM documented above. Rosetta chroot execution is not reliable for this build.
- **Out of space:** increase the Colima VM disk allocation; live-build needs substantial space for chroot, package cache, and ISO state.
- **APT or XLibre failures:** check network access and the status of the third-party XLibre repository before rebuilding.
- **NVIDIA DKMS API errors:** ByLX selects the NVIDIA 550 Backports rebuild because the original Trixie package predates the Linux 6.12 DRM API. Keep `trixie-backports` enabled and retain the NVIDIA pin in `config/archives/bylx.pref.*`.
