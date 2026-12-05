# ByLX system theme

The live image ships a complete GTK 2 / GTK 3 / xfwm4 theme named `ByLX` under
`/usr/share/themes/ByLX`. It replaces the stock Greybird-dark look that the
earlier images used.

## Palette

| Role | Colour |
| --- | --- |
| Base (text widgets, entries) | `#0B1026` |
| Window / widget background | `#101B3D` |
| Inactive surface | `#0A1024` |
| Hover surface | `#18274F` |
| Accent (selection, active borders) | `#22D3EE` |
| Deep accent (inactive borders) | `#164E63` |
| Text | `#E6F6FF` |
| Muted text | `#94A3B8` |
| Links | `#4ADE80` |
| Visited links, destructive | `#F472B6` |
| Success | `#4ADE80` |
| Warning | `#FDE68A` |
| Error | `#FB7185` |

Window decorations use the same accent set: cyan active borders, magenta close
button, cyan hide button, green maximize button. The top border line is part of
every bitmap, including the button bitmaps, so the edge colour of the frame
state is used for buttons as well and the line stays unbroken above the window
controls. The hovered button turns its own 20 px of that line green
(`#4ADE80`), which keeps the pointer position readable.

## Transparency

Real alpha requires a compositing window manager, which the image enables
(`xfwm4.xml`: `use_compositing=true`). Translucent surfaces:

- both xfce4-panel panels (top bar and bottom dock): `rgba(11, 16, 38, 0.75)`
- menus, context menus and popovers: `rgba(16, 27, 61, 0.94)`
- tooltips, notification windows and the window switcher
- the terminal: `background-mode=2` with `background-darkness=0.60`, which
  xfce4-terminal applies as the alpha channel of the `#0B1026` background
  (60% opaque)

## How it is built

`gtk-3.0/` and `gtk-2.0/` are not hand-written. `tools/theme/build-bylx-theme.sh`
clones Greybird at the tag matching the packaged `greybird-gtk-theme`
(`v3.23.3`), appends `tools/theme/bylx-colors.scss` to the shared colour
definitions, imports `tools/theme/bylx-extras.scss` last in the dark entry
points, recolours the GTK 2 colour scheme, and builds the stylesheet with
meson + sassc:

```sh
mkdir -p .cache/bylx-theme
docker run --rm --platform linux/amd64 \
  --mount type=bind,source="$PWD",target=/repo,readonly \
  --mount type=bind,source="$PWD/.cache/bylx-theme",target=/out \
  debian:trixie /bin/bash /repo/tools/theme/build-bylx-theme.sh /out
cp -a .cache/bylx-theme/gtk-2.0 .cache/bylx-theme/gtk-3.0 \
      .cache/bylx-theme/LICENSE.GPL .cache/bylx-theme/LICENSE.CC \
      config/includes.chroot/usr/share/themes/ByLX/
```

`xfwm4/` is separate: the Greybird bitmaps were recoloured to the ByLX palette
(geometry and pixel rows unchanged) with `tools/theme/recolor_xfwm4.py`, and a
ByLX `themerc` was added:

```sh
python3 tools/theme/recolor_xfwm4.py \
    <greybird-dark-xfwm4-dir> \
    config/includes.chroot/usr/share/themes/ByLX/xfwm4
```

The source bitmaps are the `xfwm4/` directory of the packaged Greybird-dark
theme (`/usr/share/themes/Greybird-dark/xfwm4` in the image).

## Where it is selected

- `etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xsettings.xml`: `Net/ThemeName=ByLX`
- `etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfwm4.xml`: `general/theme=ByLX`
- `etc/lightdm/lightdm-gtk-greeter.conf`: `theme-name=ByLX`

`scripts/smoke-test.py` fails the build if the running session does not report
`GTK_THEME_NAME=ByLX` and `XFWM4_THEME=ByLX`, or if the theme files are missing.

## Limitations

- GTK 4 / libadwaita applications (for example GNOME apps installed later) do
  not use GTK 3 themes; they keep their own light/dark styling.
- GTK 2 applications cannot render translucent panels; they use the solid
  palette.
- Window decorations are XPM bitmaps, so they are opaque by design; the
  translucency lives in the panel, menus, tooltips and terminal.
