#!/bin/sh
set -eu

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

if ! command -v gh >/dev/null 2>&1; then
    echo "GitHub CLI is required" >&2
    exit 1
fi

ACCOUNT=$(gh api user --jq .login)
if [ "$ACCOUNT" != stainleSSStar ]; then
    echo "Expected GitHub account stainleSSStar, got $ACCOUNT" >&2
    exit 1
fi

if [ ! -d .git ]; then
    git init -b main
fi

git add .
git diff --cached --check

if git ls-files | grep -Eq '^(out|binary|cache|chroot|\.build|\.cache|logs|tmp|config/includes\.chroot_(before|after)_packages)/|\.(iso|img|qcow2|vmdk|log|ppm)$'; then
    echo "Refusing to publish generated build artifacts" >&2
    exit 1
fi

if ! command -v gitleaks >/dev/null 2>&1; then
    if [ "${BYLX_ALLOW_UNSCANNED:-0}" != 1 ]; then
        echo "gitleaks is required before publication" >&2
        exit 1
    fi
    echo "Warning: proceeding without secret scanning" >&2
else
    gitleaks protect --source . --staged --no-banner --redact
fi

if ! git rev-parse --verify HEAD >/dev/null 2>&1; then
    git commit -m "Initial ByLX source"
elif ! git diff --cached --quiet; then
    git commit -m "Update ByLX source"
fi

if command -v gitleaks >/dev/null 2>&1; then
    gitleaks detect --source . --no-banner --redact
elif [ "${BYLX_ALLOW_UNSCANNED:-0}" != 1 ]; then
    echo "gitleaks is required before publication" >&2
    exit 1
fi

EXPECTED_REMOTE=https://github.com/stainleSSStar/ByLX.git
if ! git remote get-url origin >/dev/null 2>&1; then
    gh repo create stainleSSStar/ByLX \
        --public \
        --source=. \
        --remote=origin \
        --description "Debian 13 XFCE live ISO with XLibre and broad hardware support"
fi

REMOTE=$(git remote get-url origin)
case "$REMOTE" in
    "$EXPECTED_REMOTE"|git@github.com:stainleSSStar/ByLX.git)
        ;;
    *)
        echo "Refusing to push to unexpected remote: $REMOTE" >&2
        exit 1
        ;;
esac

git push -u origin main

gh repo view stainleSSStar/ByLX \
    --json nameWithOwner,visibility,defaultBranchRef,url
