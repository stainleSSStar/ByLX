#!/bin/bash
# Build the ByLX GTK theme (GTK 2 + GTK 3) from the Greybird sources.
#
# The theme shipped in config/includes.chroot/usr/share/themes/ByLX is derived
# from Greybird (GPL-2.0-or-later / CC-BY-SA-3.0, see the LICENSE files copied
# next to the theme). Instead of patching the 2000+ generated CSS lines, this
# script rebuilds the stylesheet from upstream Sass with the ByLX palette:
#
#   1. clone Greybird at the tag matching the packaged greybird-gtk-theme
#   2. append tools/theme/bylx-colors.scss to the shared colour definitions
#   3. import tools/theme/bylx-extras.scss last in the dark entry points
#   4. recolour the GTK 2 gtkrc colour scheme
#   5. build with meson + sassc and stage gtk-2.0, gtk-3.0 and index.theme
#
# Usage (normally inside a Debian trixie container):
#
#   docker run --rm --platform linux/amd64 \
#     --mount type=bind,source="$PWD",target=/repo,readonly \
#     --mount type=bind,source="$PWD/.cache/bylx-theme",target=/out \
#     debian:trixie /repo/tools/theme/build-bylx-theme.sh /out
#
# The window decorations (xfwm4) are NOT taken from here: they are the
# recoloured XPM set already committed under the theme's xfwm4/ directory.
set -euo pipefail

OUT="${1:?usage: build-bylx-theme.sh <output-directory>}"
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GREYBIRD_TAG="v3.23.3"
GREYBIRD_URL="https://github.com/shimmerproject/greybird.git"

WORK="$(mktemp -d)"
SRC="$WORK/greybird"
BUILD="$WORK/build"
STAGE="$WORK/stage"
trap 'rm -rf "$WORK"' EXIT

echo "==> installing build dependencies"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
    ca-certificates git meson ninja-build sassc libglib2.0-bin libglib2.0-dev-bin \
    libgdk-pixbuf2.0-bin librsvg2-common python3 >/dev/null

echo "==> cloning Greybird $GREYBIRD_TAG"
git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$GREYBIRD_TAG" "$GREYBIRD_URL" "$SRC"

echo "==> applying the ByLX palette"
cat "$SELF_DIR/bylx-colors.scss" >>"$SRC/light/gtk-3.0/_colors.scss"
for dir in light/gtk-3.0 dark/gtk-3.0; do
    cp "$SELF_DIR/bylx-extras.scss" "$SRC/$dir/_bylx.scss"
done
# dark/gtk-3.0/gtk-contained-dark.scss is a symlink to the light one.
for entry in dark/gtk-3.0/gtk-contained.scss light/gtk-3.0/gtk-contained-dark.scss; do
    printf "\n@import 'bylx';\n" >>"$SRC/$entry"
done

echo "==> recolouring the GTK 2 colour scheme"
python3 - "$SRC/dark/gtk-2.0/gtkrc" <<'PY'
import re
import sys

path = sys.argv[1]
colors = {
    "bg_color": "#101B3D",
    "selected_bg_color": "#22D3EE",
    "base_color": "#0B1026",
    "fg_color": "#E6F6FF",
    "selected_fg_color": "#06101F",
    "text_color": "#E6F6FF",
    "tooltip_bg_color": "#0B1026",
    "tooltip_fg_color": "#E6F6FF",
    "link_color": "#4ADE80",
    "panel_bg": "#0B1026",
    "fm_color": "#E6F6FF",
    "bg_color_dark": "#0B1026",
    "text_color_dark": "#E6F6FF",
}

pattern = re.compile(r'^(gtk-color-scheme\s*=\s*")([^"]*)(".*)$')
out = []
replaced = 0
with open(path, encoding="utf-8") as handle:
    for line in handle:
        match = pattern.match(line.rstrip("\n"))
        if not match:
            out.append(line)
            continue
        head, scheme, tail = match.groups()
        pairs = []
        for pair in scheme.split("\\n"):
            if ":" not in pair:
                pairs.append(pair)
                continue
            key, _value = pair.split(":", 1)
            key = key.strip()
            pairs.append(f"{key}:{colors.get(key, _value.strip())}")
        out.append(head + "\\n".join(pairs) + tail + "\n")
        replaced += 1

with open(path, "w", encoding="utf-8") as handle:
    handle.writelines(out)

if replaced == 0:
    raise SystemExit("no gtk-color-scheme lines found in " + path)
print(f"    recoloured {replaced} gtk-color-scheme lines")
PY

echo "==> building"
meson setup "$BUILD" "$SRC" >"$WORK/meson.log" 2>&1 || { cat "$WORK/meson.log"; exit 1; }
if ! ninja -C "$BUILD" >"$WORK/ninja.log" 2>&1; then
    cp "$WORK/ninja.log" "$OUT/ninja.log" 2>/dev/null || true
    grep -n -A25 '^FAILED' "$WORK/ninja.log" || tail -60 "$WORK/ninja.log"
    exit 1
fi
DESTDIR="$STAGE" meson install -C "$BUILD" --no-rebuild >"$WORK/install.log" 2>&1 \
    || { cat "$WORK/install.log"; exit 1; }

THEME_DIR="$STAGE/usr/local/share/themes/Greybird-dark"
if [ ! -s "$THEME_DIR/gtk-3.0/gtk.css" ]; then
    echo "error: gtk.css was not produced" >&2
    exit 1
fi

echo "==> staging the theme into $OUT"
mkdir -p "$OUT"
rm -rf "$OUT/gtk-2.0" "$OUT/gtk-3.0" "$OUT/ninja.log"
# The output directory is often a host mount (macOS/Colima), where preserving
# ownership is not permitted; keep modes and timestamps only.
cp -a --no-preserve=ownership "$THEME_DIR/gtk-2.0" "$OUT/gtk-2.0"
cp -a --no-preserve=ownership "$THEME_DIR/gtk-3.0" "$OUT/gtk-3.0"
cp -a --no-preserve=ownership "$THEME_DIR/index.theme" "$OUT/index.theme"
cp -a --no-preserve=ownership "$SRC/LICENSE.GPL" "$OUT/LICENSE.GPL"
cp -a --no-preserve=ownership "$SRC/LICENSE.CC" "$OUT/LICENSE.CC"

echo "==> sanity checks"
grep -q 'rgba(11, 16, 38, 0.75)' "$OUT/gtk-3.0/gtk.css" || { echo "error: panel alpha missing" >&2; exit 1; }
grep -q '#22D3EE' "$OUT/gtk-3.0/gtk.css" || { echo "error: accent colour missing" >&2; exit 1; }
grep -q '#22D3EE' "$OUT/gtk-2.0/gtkrc" || { echo "error: GTK 2 palette missing" >&2; exit 1; }
echo "    gtk-3.0: $(find "$OUT/gtk-3.0" -type f | wc -l) files, $(du -sh "$OUT/gtk-3.0" | cut -f1)"
echo "    gtk-2.0: $(find "$OUT/gtk-2.0" -type f | wc -l) files, $(du -sh "$OUT/gtk-2.0" | cut -f1)"
echo "done"
