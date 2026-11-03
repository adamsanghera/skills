#!/bin/bash
# Wire the live Cursor config locations into this repo (symlinks, not copies).
# Usage: ./install.sh

set -e

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
CURSOR_DIR="$HOME/.cursor"

# Move an existing real file/dir out of the way; leave symlinks to be replaced.
backup_if_real() {
    local path="$1"
    if [ -e "$path" ] && [ ! -L "$path" ]; then
        local backup="${path}.backup.$(date +%s)"
        mv "$path" "$backup"
        echo "  ⚠ backed up existing $path -> $backup"
    fi
}

link() {
    local target="$1"
    local linkpath="$2"
    backup_if_real "$linkpath"
    rm -f "$linkpath"
    ln -s "$target" "$linkpath"
    echo "  ✓ $linkpath -> $target"
}

mkdir -p "$CURSOR_DIR/rules"

echo "Linking skills..."
link "$REPO_DIR/skills" "$CURSOR_DIR/skills"

echo "Linking rules (per file)..."
for rule in "$REPO_DIR"/rules/*.mdc; do
    link "$rule" "$CURSOR_DIR/rules/$(basename "$rule")"
done

echo ""
echo "Done. Edits through ~/.cursor/* and through this repo are the same files."
