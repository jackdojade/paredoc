#!/usr/bin/env bash
set -euo pipefail

SKILL_NAME="asd-ste100"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

TARGETS=(
  "$HOME/.agents/skills"
  "$HOME/.gemini/config/skills"
  "$HOME/.codex/skills"
  "$HOME/.claude/skills"
)

for dir in "${TARGETS[@]}"; do
  mkdir -p "$dir"
  link="$dir/$SKILL_NAME"
  if [ -L "$link" ] || [ -e "$link" ]; then
    rm -rf "$link"
  fi
  ln -s "$REPO_DIR" "$link"
  echo "Installed: $link -> $REPO_DIR"
done
