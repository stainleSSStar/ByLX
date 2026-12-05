# Hardware testing checklist

Use this checklist for each ByLX ISO candidate. Record the machine, BIOS/UEFI firmware version, GPU, CPU, storage controller, networking devices, and test date. Mark items **Pass**, **Fail**, or **Not tested**; attach logs for failures.

Physical hardware cannot be fully covered by automated testing. VM success does not prove BIOS/UEFI, GPU, Wi-Fi, audio, suspend, or peripheral compatibility.

## Current candidate

- ISO: `out/ByLX-13-amd64.iso`
- Size: `2260500480` bytes (about 2.10 GiB)
- SHA-256: `d493f877a2d6db89e09294f949afa9a0526c129eba35a375b0fddf43a0878e28`
- Source commit: `70306eb74374b815b60062bd498cd7a1ee9e4266`
- Built at: `2026-12-05T14:59:19Z`
- Architecture: `amd64` / `x86_64`
- Build manifest: `out/ByLX-13-amd64.build-manifest.json`

This candidate comes from a from-scratch build: a fresh builder image, a fresh source snapshot of the commit above, and a full `lb build` with no reused chroot.

Automated validation completed:

- The checksum file verifies the release ISO successfully.
- El Torito catalog contains both BIOS (`/isolinux/isolinux.bin`) and UEFI (`/boot/grub/efi.img`) boot images.
- The ISO has an MBR/GPT/APM hybrid system area.
- Strict SeaBIOS and OVMF TCG tests passed against the actual release ISO. Both reached the live login, passed component checks, and started an active XFCE X11 session.
- The initramfs shipped in the ISO contains the ByLX Plymouth theme and selects it: `etc/plymouth/plymouthd.conf` carries `Theme=bylx`, so the boot splash does not fall back to the stock theme.
- Both firmware modes verified the ByLX wallpaper initialization marker and the executable `Install ByLX` desktop launcher; the desktop screenshots show the 3840×2156 wallpaper applied.
- Desktop screenshots and serial evidence are recorded in `out/smoke/bios/` and `out/smoke/uefi/`; the combined result is `out/smoke/smoke-report.json`.
- Installed-package checks confirmed XLibre, XFCE, Fish, Calamares, Plymouth, and the NVIDIA 550 Backports driver; `xserver-xorg-core` is absent.
- The embedded filesystem contains the APFS and NVIDIA DKMS modules and no private DKMS key.
- The default live login is `user` with password `live`.
- `nvidia-persistenced` reports failure in QEMU because no NVIDIA GPU is present; physical NVIDIA hardware still requires validation.

## Known limitations

- **NVIDIA with Secure Boot enabled:** the NVIDIA DKMS modules are built and signed during the build with a locally generated MOK (`/var/lib/dkms/mok.key`). The private key is deliberately not shipped, and a live ISO cannot enrol a MOK into the firmware. With Secure Boot on, the kernel refuses to load `nvidia-current.ko`, so the system falls back to XLibre modesetting without the proprietary driver and `nvidia-smi` is unavailable. Disable Secure Boot when testing the NVIDIA driver.
- QEMU validation cannot cover GPU, Wi-Fi, audio, suspend, or peripheral behaviour; those items stay **Not tested** until they are run on hardware.

## Before testing

- [ ] Back up important data from the test machine.
- [ ] Use a disposable system or VM for installer tests that erase disks.
- [ ] Verify the ISO against `out/ByLX-13-amd64.iso.sha256`.
- [ ] Confirm the ISO targets amd64 (`x86_64`); ARM and 32-bit systems are unsupported.
- [ ] Write the USB device using the safety warning in the [README](../README.md#write-the-iso-to-usb).

## Boot and firmware

- [ ] Boot in legacy BIOS mode from the ISO.
- [ ] Boot in x86_64 UEFI mode from the same ISO.
- [ ] Confirm the ByLX boot menu appears in both modes.
- [ ] Confirm the live desktop starts without emergency mode or graphics fallback.
- [ ] Disable Secure Boot for unsigned test media; record any firmware-specific boot restrictions.
- [ ] Reboot after the live session and confirm firmware settings were not changed unexpectedly.

Useful checks inside the live system:

```sh
uname -m
cat /etc/os-release
```

## Desktop and graphics

- [ ] XFCE starts on XLibre/X11 and reaches the native display resolution.
- [ ] Window manager, panel, Thunar, terminal, and settings applications launch.
- [ ] Intel/AMD open drivers render correctly and pass a basic `glxinfo -B` check.
- [ ] NVIDIA systems load the proprietary driver and report the expected GPU with `nvidia-smi`.
- [ ] External displays, hotplug, and display rotation work where supported.
- [ ] Suspend/resume restores display, networking, and audio.
- [ ] Cyan, magenta, and green branding appears consistently.
- [ ] The canonical wallpaper is visible at `/usr/share/backgrounds/bylx/byLX-wallpaper.jpg`.
- [ ] The terminal is semi-transparent over the wallpaper and the ByLX colour scheme is active.
- [ ] The ByLX Plymouth animation with its progress bar appears during boot.
- [ ] The boot menu shows the ByLX splash and the `ByLX 13 Live` entries in BIOS and UEFI mode.
- [ ] `fastfetch`, `mc` (ByLX skin), `btop` (ByLX theme), and `brave-origin-stable` start.

## Networking and audio

- [ ] Ethernet link, DHCP, DNS, and HTTPS work.
- [ ] Wi-Fi scanning, association, and reconnect after wake work.
- [ ] Bluetooth pairing and audio routing work where firmware is available.
- [ ] Speakers, headphones, microphone, and volume controls work through PipeWire.
- [ ] Captive portals and WPA2/WPA3 networks behave as expected.

## Storage and peripherals

- [ ] Internal NVMe and SATA devices are detected.
- [ ] USB flash drives and external disks mount through the desktop.
- [ ] FAT32, exFAT, NTFS, and ext4 media can be read and written as appropriate.
- [ ] HFS+ media are readable where supported.
- [ ] Treat APFS as experimental if enabled; test only with backed-up, non-critical data.
- [ ] Printing and scanning work for each supported model tested.
- [ ] Webcam, card reader, and laptop function keys work where applicable.

## Calamares installation

- [ ] Start Calamares from the live session and complete language, timezone, keyboard, and user setup.
- [ ] Test an erase-disk install on a disposable BIOS/MBR system.
- [ ] Test an erase-disk install on a disposable UEFI/GPT system.
- [ ] Confirm partitioning and filesystem creation complete without errors.
- [ ] Reboot into the installed system without the USB device.
- [ ] Confirm the installed system detects hardware, networking, and graphics.
- [ ] Confirm the installed desktop uses the same wallpaper and branding.
- [ ] Record installer logs for any failed step.

## Reporting

Include the ISO checksum, hardware details, boot mode, reproduction steps, and relevant logs. Do not include credentials, serial numbers, or other sensitive data in public reports.
