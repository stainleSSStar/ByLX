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

if git diff --cached --name-only | grep -Eq '^(out|binary|cache|chroot|\.build|\.cache|logs|tmp)/|\.(iso|img|qcow2|vmdk|log|ppm)$'; then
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

if ! git remote get-url origin >/dev/null 2>&1; then
    gh repo create stainleSSStar/ByLX \
        --public \
        --source=. \
        --remote=origin \
        --push \
        --description "Debian 13 XFCE live ISO with XLibre and broad hardware support"
else
    git push -u origin main
fi

gh repo view stainleSSStar/ByLX \
    --json nameWithOwner,visibility,defaultBranchRef,url
