# ByLX theme

Derived from [Greybird](https://github.com/shimmerproject/greybird) (tag `v3.23.3`,
the version packaged in Debian 13) by `tools/theme/build-bylx-theme.sh`:

- `gtk-3.0/` and `gtk-2.0/` are rebuilt from the Greybird Sass sources with the
  ByLX palette (`tools/theme/bylx-colors.scss`) and the ByLX translucency layer
  (`tools/theme/bylx-extras.scss`). Real alpha needs a compositing window
  manager; ByLX enables xfwm4 compositing.
- `xfwm4/` holds the Greybird window decoration bitmaps recoloured to the ByLX
  palette, plus a ByLX `themerc`.

Greybird is licensed under GPL-2.0-or-later (code) and CC-BY-SA-3.0 (artwork);
see `LICENSE.GPL` and `LICENSE.CC` in this directory.
