#!/bin/bash
# Render the ByLX boot-menu splash images from the committed logo.
#
# The PNGs under config/includes.binary/ are committed assets, exactly like the
# wallpaper and the Plymouth logo: live-build copies them into the ISO and
# skips its own splash.svg conversion when a splash.png is already present.
# This script only documents how the images were produced and allows
# regenerating them.
#
# Usage: tools/theme/make-boot-splash.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LOGO="$ROOT/config/includes.chroot/usr/share/plymouth/themes/bylx/logo.png"
OUT_ISOLINUX="$ROOT/config/includes.binary/isolinux/splash.png"
OUT_GRUB="$ROOT/config/includes.binary/boot/grub/splash.png"

# GRUB only decodes 8-bit PNG, so the images are written with -depth 8.

# Palette, shared with the Plymouth theme and the GTK/xfwm4 theme.
BG_TOP="#0B1026"
BG_BOTTOM="#06101F"
CYAN="#22D3EE"
MAGENTA="#F472B6"
GREEN="#4ADE80"
TAGLINE="Debian 13  ·  XFCE  ·  XLibre"

# Any sans-serif face works; the text is baked into the PNG.
FONT=""
for candidate in \
    "${BYLX_SPLASH_FONT:-}" \
    /System/Library/Fonts/HelveticaNeue.ttc \
    /System/Library/Fonts/Helvetica.ttc \
    /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf \
    /usr/share/fonts/dejavu/DejaVuSans.ttf
do
    if [ -n "$candidate" ] && [ -f "$candidate" ]; then
        FONT="$candidate"
        break
    fi
done
if [ -z "$FONT" ]; then
    echo "ByLX boot splash: no usable font found, set BYLX_SPLASH_FONT" >&2
    exit 1
fi

command -v magick >/dev/null 2>&1 || {
    echo "ByLX boot splash: ImageMagick 7 (magick) is required" >&2
    exit 1
}

render() {
    local width=$1 height=$2 out=$3
    local logo_h=$((height * 20 / 100))
    local logo_y=$((height * 6 / 100))
    local text_y=$((logo_y + logo_h + height * 4 / 100))
    local line_y=$((text_y + height * 7 / 100))
    local line_w=$((width * 50 / 100))
    local line_h=$((height / 160))
    [ "$line_h" -lt 2 ] && line_h=2
    local pointsize=$((height * 33 / 1000))

    local work
    work="$(mktemp -d "$ROOT/.cache/bylx-boot-splash.XXXXXX")"
    magick "$LOGO" -resize "x${logo_h}" "$work/logo.png"

    # Horizontal cyan -> magenta -> green line, built from two rotated
    # gradients; sparse-color cannot interpolate three collinear stops.
    local seg=$((line_w / 2))
    magick -size "${line_h}x${seg}" "gradient:${CYAN}-${MAGENTA}" -rotate -90 "$work/seg1.png"
    magick -size "${line_h}x${seg}" "gradient:${MAGENTA}-${GREEN}" -rotate -90 "$work/seg2.png"
    magick "$work/seg1.png" "$work/seg2.png" +append "$work/line.png"

    magick -size "${width}x${height}" "gradient:${BG_TOP}-${BG_BOTTOM}" \
        "$work/logo.png" -geometry "+$(( (width - logo_h) / 2 ))+${logo_y}" -composite \
        "$work/line.png" -geometry "+$(( (width - line_w) / 2 ))+${line_y}" -composite \
        -font "$FONT" -pointsize "$pointsize" -fill "$CYAN" -gravity North \
        -annotate "+0+${text_y}" "$TAGLINE" \
        -depth 8 -strip "$out"
    rm -rf "$work"
    echo "wrote $out (${width}x${height})"
}

mkdir -p "$(dirname "$OUT_ISOLINUX")" "$(dirname "$OUT_GRUB")"
render 640 480 "$OUT_ISOLINUX"
render 800 600 "$OUT_GRUB"
