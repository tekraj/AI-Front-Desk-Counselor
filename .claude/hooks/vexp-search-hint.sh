#!/bin/sh
# vexp-search-hint: what a search did not print (Claude Code, PostToolUse). Fails open. Managed by vexp.
VEXP_BIN="/home/tekraj/.vscode-server/extensions/vexp.vexp-vscode-3.6.1-linux-x64/binaries/vexp-core-linux-x64/vexp-core"
# An extension upgrade removes the versioned folder above; fall back to the
# newest installed vexp extension binary. Managed by vexp.
if [ ! -x "$VEXP_BIN" ]; then
  case "$VEXP_BIN" in
    */extensions/vexp.vexp-vscode-*)
      _vexp_ext_root="${VEXP_BIN%%/vexp.vexp-vscode-*}"
      _vexp_latest="$(ls -d "$_vexp_ext_root"/vexp.vexp-vscode-*/binaries/*/vexp-core* 2>/dev/null | sort -V 2>/dev/null | tail -n 1)"
      [ -n "$_vexp_latest" ] && [ -x "$_vexp_latest" ] && VEXP_BIN="$_vexp_latest"
      ;;
  esac
fi
[ -x "$VEXP_BIN" ] || exit 0
VEXP_HOOK_AGENT="claude-code" "$VEXP_BIN" search-hint 2>/dev/null
exit 0
