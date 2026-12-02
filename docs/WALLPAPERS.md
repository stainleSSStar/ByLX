# Wallpapers

ByLX installs its canonical wallpaper at:

```text
/usr/share/backgrounds/bylx/byLX-wallpaper.png
```

The image must be a PNG readable by all users. Keep the destination path unchanged so XFCE configuration and installed systems continue to reference the same file.

## Replace it in a live or installed system

Back up the current image, then install the replacement as root:

```sh
sudo cp /usr/share/backgrounds/bylx/byLX-wallpaper.png \
  /usr/share/backgrounds/bylx/byLX-wallpaper.png.bak
sudo install -m 0644 /path/to/new-wallpaper.png \
  /usr/share/backgrounds/bylx/byLX-wallpaper.png
```

Log out and back in. If XFCE still shows the previous image, open **Settings → Desktop → Background** and select `/usr/share/backgrounds/bylx/byLX-wallpaper.png`.

This changes only the running live or installed system; it does not modify the ISO.

## Replace it for future ISOs

1. Replace the source wallpaper asset used by the build with a PNG.
2. Ensure the build installs it to `/usr/share/backgrounds/bylx/byLX-wallpaper.png` with mode `0644`.
3. Keep any XFCE background configuration pointed at that canonical path.
4. Rebuild with `scripts/build.sh` and test both the live session and installed system.

Do not rely on a file in the live user's home directory: Calamares installations need the wallpaper under `/usr/share/backgrounds/bylx/`.

## Validate

Inside the live or installed system:

```sh
file /usr/share/backgrounds/bylx/byLX-wallpaper.png
test -r /usr/share/backgrounds/bylx/byLX-wallpaper.png
```

Confirm the image is a valid PNG, has suitable resolution for the target display, and is visible after a new login.
