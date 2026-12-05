# Wallpapers

ByLX installs its canonical wallpaper at:

```text
/usr/share/backgrounds/bylx/byLX-wallpaper.jpg
```

The file is a JPEG so the 16:9 image stays small inside the ISO. Keep the destination path unchanged: the XFCE background helper, the LightDM greeter, and the Calamares branding all reference it.

The same image is kept in the repository at `assets/wallpaper/bylx-default.jpg`, and CI checks that both copies are identical.

## Replace it in a live or installed system

Back up the current image, then install the replacement as root:

```sh
sudo cp /usr/share/backgrounds/bylx/byLX-wallpaper.jpg \
  /usr/share/backgrounds/bylx/byLX-wallpaper.jpg.bak
sudo install -m 0644 /path/to/new-wallpaper.jpg \
  /usr/share/backgrounds/bylx/byLX-wallpaper.jpg
```

Log out and back in. If XFCE still shows the previous image, open **Settings → Desktop → Background** and select `/usr/share/backgrounds/bylx/byLX-wallpaper.jpg`.

This changes only the running live or installed system; it does not modify the ISO.

## Replace it for future ISOs

1. Replace `assets/wallpaper/bylx-default.jpg` with the new image.
2. Copy it to `config/includes.chroot/usr/share/backgrounds/bylx/byLX-wallpaper.jpg` with mode `0644`.
3. Keep the XFCE, LightDM, and Calamares references pointed at that canonical path.
4. Rebuild with `./scripts/build-docker.sh` and test both the live session and installed system. `scripts/build.sh` runs only as root inside the builder container, so it is not a host entrypoint.

There is no render script: the wallpaper is a committed asset. Do not rely on a file in the live user's home directory, because Calamares installations need the wallpaper under `/usr/share/backgrounds/bylx/`.

## Validate

Inside the live or installed system:

```sh
file /usr/share/backgrounds/bylx/byLX-wallpaper.jpg
test -r /usr/share/backgrounds/bylx/byLX-wallpaper.jpg
```

Confirm the image is a valid JPEG, has suitable resolution for the target display, and is visible after a new login.
