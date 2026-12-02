#!/bin/bash
# Wire the live Cursor, Pi, and Claude Code config locations into this repo
# (symlinks, not copies).
# Usage: ./install.sh

set -e

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
CURSOR_DIR="$HOME/.cursor"
PI_DIR="$HOME/.pi/agent"
CLAUDE_SKILLS_DIR="$HOME/.claude/skills"

# Skills Claude Code gets from the mem repo instead of this one:
# memory -> mem, and mem-consolidate.
CLAUDE_SKIP="memory mem-consolidate"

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

# Remove links into this repo whose target was deleted (a skill or rule
# that left the repo). Links owned by other repos are never touched.
prune_dangling() {
    local dir="$1" path
    [ -d "$dir" ] || return 0
    for path in "$dir"/*; do
        [ -L "$path" ] && [ ! -e "$path" ] || continue
        case "$(readlink "$path")" in
            "$REPO_DIR"/*) rm "$path"; echo "  ✗ removed dangling $path" ;;
        esac
    done
}

echo "Pruning links to files this repo no longer has..."
for d in "$CURSOR_DIR/rules" "$PI_DIR/skills" "$CLAUDE_SKILLS_DIR"; do
    prune_dangling "$d"
done

mkdir -p "$CURSOR_DIR/rules"

echo "Linking skills..."
link "$REPO_DIR/skills" "$CURSOR_DIR/skills"

echo "Linking rules (per file)..."
for rule in "$REPO_DIR"/rules/*.mdc; do
    link "$rule" "$CURSOR_DIR/rules/$(basename "$rule")"
done

# Per-skill links into a skills dir that other repos also link into.
# Usage: link_skills_into <dir> "<space-separated names to skip>"
link_skills_into() {
    local skills_dir="$1" skip="$2" dir name linkpath current
    mkdir -p "$skills_dir"
    for dir in "$REPO_DIR"/skills/*/; do
        name="$(basename "$dir")"
        linkpath="$skills_dir/$name"
        case " $skip " in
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
}

echo "Linking skills into Pi (per skill)..."
link_skills_into "$PI_DIR/skills" ""

echo "Linking Pi standing instructions..."
link "$REPO_DIR/pi/AGENTS.md" "$PI_DIR/AGENTS.md"

echo "Linking skills into Claude Code (per skill)..."
link_skills_into "$CLAUDE_SKILLS_DIR" "$CLAUDE_SKIP"

echo "Importing rules into Claude Code..."
CLAUDE_MD="$HOME/.claude/CLAUDE.md"
IMPORT_LINE="@$REPO_DIR/claude/rules.md"
# An older install symlinked CLAUDE.md into this repo; appending through
# that link would edit a tracked file.
if [ -L "$CLAUDE_MD" ]; then
    case "$(readlink "$CLAUDE_MD")" in
        "$REPO_DIR"/*)
            echo "  ✗ $CLAUDE_MD is a symlink into this repo. Replace it with a real file, then re-run." >&2
            exit 1 ;;
    esac
fi
touch "$CLAUDE_MD"
if grep -qxF "$IMPORT_LINE" "$CLAUDE_MD"; then
    echo "  ✓ $CLAUDE_MD already imports claude/rules.md"
else
    printf '\n%s\n' "$IMPORT_LINE" >> "$CLAUDE_MD"
    echo "  ✓ appended $IMPORT_LINE to $CLAUDE_MD"
fi

echo ""
echo "Done. Edits through ~/.cursor/*, ~/.pi/agent/skills/*, ~/.claude/skills/* and this repo are the same files."
echo "Reload an open Pi session with /reload; restart Claude Code to load rule changes."
