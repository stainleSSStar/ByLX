# Hardware testing checklist

Use this checklist for each ByLX ISO candidate. Record the machine, BIOS/UEFI firmware version, GPU, CPU, storage controller, networking devices, and test date. Mark items **Pass**, **Fail**, or **Not tested**; attach logs for failures.

Physical hardware cannot be fully covered by automated testing. VM success does not prove BIOS/UEFI, GPU, Wi-Fi, audio, suspend, or peripheral compatibility.

## Current candidate

- ISO: `out/ByLX-13-amd64.iso`
- Size: `2080374784` bytes (about 1.94 GiB)
- SHA-256: `c67f7635c203700bf24b603b90dfea102034fef73165eef4e0ff2357c69c3760`
- Build date: `2026-12-02T05:31:12Z`
- Architecture: `amd64` / `x86_64`

Automated validation completed:

- El Torito catalog contains both BIOS (`/isolinux/isolinux.bin`) and UEFI (`/boot/grub/efi.img`) boot images.
- The ISO has an MBR/GPT/APM hybrid system area.
- SeaBIOS and OVMF TCG boots reached the graphical boot screen and ByLX LightDM greeter.
- A serial-enabled UEFI diagnostic boot reached the live-system login prompt.
- A temporary autologin diagnostic image derived from the candidate reached the XFCE desktop with the ByLX wallpaper and `Install ByLX` launcher. The diagnostic image is not the release artifact.
- Installed-package checks confirmed XLibre, XFCE, Fish, Calamares, and the NVIDIA 550 Backports driver; `xserver-xorg-core` is absent.
- The default live login is `user` with password `live`.
- `nvidia-persistenced` reports failure in QEMU because no NVIDIA GPU is present; physical NVIDIA hardware still requires validation.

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
- [ ] Cyan, navy, and magenta branding appears consistently.
- [ ] The canonical wallpaper is visible at `/usr/share/backgrounds/bylx/byLX-wallpaper.png`.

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
