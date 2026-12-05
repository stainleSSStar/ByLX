FROM --platform=linux/arm64 debian:trixie@sha256:5f7804931eafcc35b5b18ed000c1858c88a5773ff78e1316e6bb6d10d0615fa0

ENV DEBIAN_FRONTEND=noninteractive
ENV TZ=UTC
ENV LANG=C.UTF-8
ENV LC_ALL=C.UTF-8

RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl gnupg jq git rsync \
      live-build debootstrap squashfs-tools xorriso \
      isolinux syslinux-common grub-common mtools dosfstools \
      qemu-user-static binfmt-support \
      qemu-system-x86 qemu-utils ovmf socat imagemagick \
      shellcheck libxml2-utils desktop-file-utils fish \
      python3 python3-pil \
      zstd xz-utils lz4 \
    && dpkg --add-architecture amd64 \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
      syslinux-utils:amd64 grub-efi-amd64-bin:amd64 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/bylx
CMD ["/bin/bash"]
