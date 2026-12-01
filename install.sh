#!/bin/bash
# Wire the live Cursor and Claude Code config locations into this repo
# (symlinks, not copies).
# Usage: ./install.sh

set -e

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
CURSOR_DIR="$HOME/.cursor"
CLAUDE_SKILLS_DIR="$HOME/.claude/skills"

# Skills Claude Code gets from their upstream repos instead of this one:
# memory -> mem (mem repo), mem-consolidate (mem repo),
# diffview-comments / mdview-comments -> galley-comments (diff-viewer repo).
CLAUDE_SKIP="memory mem-consolidate diffview-comments mdview-comments"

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

echo "Linking skills into Claude Code (per skill)..."
mkdir -p "$CLAUDE_SKILLS_DIR"
for dir in "$REPO_DIR"/skills/*/; do
    name="$(basename "$dir")"
    linkpath="$CLAUDE_SKILLS_DIR/$name"
    case " $CLAUDE_SKIP " in
        *" $name "*) echo "  - skipped $name (provided upstream)"; continue ;;
    esac
    # Don't clobber a symlink that some other repo owns.
    if [ -L "$linkpath" ]; then
        current="$(readlink "$linkpath")"
        if [ "${current%/}" != "${dir%/}" ] && [ "${current#"$REPO_DIR"/}" = "$current" ]; then
            echo "  ⚠ skipped $name: $linkpath already points to $current"
            continue
        fi
    fi
    link "${dir%/}" "$linkpath"
done

echo "Importing rules into Claude Code..."
CLAUDE_MD="$HOME/.claude/CLAUDE.md"
IMPORT_LINE="@$REPO_DIR/claude/rules.md"
touch "$CLAUDE_MD"
if grep -qxF "$IMPORT_LINE" "$CLAUDE_MD"; then
    echo "  ✓ $CLAUDE_MD already imports claude/rules.md"
else
    printf '\n%s\n' "$IMPORT_LINE" >> "$CLAUDE_MD"
    echo "  ✓ appended $IMPORT_LINE to $CLAUDE_MD"
fi

echo ""
echo "Done. Edits through ~/.cursor/*, ~/.claude/skills/* and this repo are the same files."
