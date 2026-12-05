# Security policy

ByLX is an independent Debian-based live image. Security issues in Debian, the Linux kernel, XFCE, XLibre, NVIDIA drivers, or other upstream components should also be reported to their respective upstream projects.

## Reporting a ByLX-specific issue

Do not include credentials, private keys, tokens, personal data, or exploitable details in a public issue. Use GitHub's private vulnerability reporting for `stainleSSStar/ByLX` when available, or open a minimal issue asking for a private contact channel.

Include:

- ByLX ISO filename and SHA-256.
- Hardware model and CPU/GPU/wireless/printer models as relevant.
- BIOS or UEFI boot mode.
- Whether the problem occurs in the live session, installer, or installed system.
- Sanitized logs and reproduction steps.

## Build trust boundaries

- The Docker builder pins the Debian base image by digest.
- Debian, XLibre, and Brave APT repositories are signature-verified.
- The XLibre and Brave repository signing keys are pinned in `scripts/test-container.sh` and shipped from `config/archives/`.
- The standard `brave-browser*` packages are pinned to priority `-1`, so only `brave-origin` can be installed.
- Generated ISOs, caches, logs, and local credentials must not be committed.
