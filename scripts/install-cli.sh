#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
ROOT_DIR="$(cd -P "$SCRIPT_DIR/.." >/dev/null 2>&1 && pwd)"
TARGET_SCRIPT="$ROOT_DIR/start.sh"
BIN_DIR="${MEDIALENS_BIN_DIR:-$HOME/.local/bin}"
LINK_PATH="$BIN_DIR/medialens"

chmod +x "$TARGET_SCRIPT" "$SCRIPT_DIR/install-cli.sh"
mkdir -p "$BIN_DIR"
ln -sf "$TARGET_SCRIPT" "$LINK_PATH"

echo "Installed global CLI command: $LINK_PATH -> $TARGET_SCRIPT"
case ":$PATH:" in
  *":$BIN_DIR:"*)
    echo "Ready! Run 'medialens' from any directory in your terminal."
    ;;
  *)
    echo ""
    echo "Note: $BIN_DIR is not currently on your PATH."
    echo "Add this line to ~/.zshrc or ~/.bashrc:"
    echo "  export PATH=\"$BIN_DIR:\$PATH\""
    ;;
esac
