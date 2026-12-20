#!/bin/bash
# Copy the transitive runtime DLL closure of a Windows executable into a
# destination folder, so it runs without MSYS2 on PATH.
#   tools/windows/copy_dlls.sh <exe> <dest_dir> [extra_search_dir ...]
# Search order: dest dir, exe dir, /ucrt64/bin, $WIN64_DLL_DIRS, extra dirs.
# System DLLs (kernel32, user32, api-ms-*, ...) ship with Windows and are
# skipped. Fails loudly when a non-system DLL cannot be found.
set -euo pipefail
EXE=$1
DEST=$2
shift 2
mkdir -p "$DEST"
OBJDUMP=${OBJDUMP:-objdump}
command -v "$OBJDUMP" >/dev/null 2>&1 || OBJDUMP=x86_64-w64-mingw32-objdump
SEARCH_DIRS="$DEST $(dirname "$EXE") /ucrt64/bin ${WIN64_DLL_DIRS:-} $*"
is_system_dll() {
  case "$(printf '%s' "$1" | tr 'A-Z' 'a-z')" in
    kernel32.dll|kernelbase.dll|user32.dll|gdi32.dll|gdi32full.dll|winmm.dll|\
    imm32.dll|ole32.dll|oleaut32.dll|version.dll|uuid.dll|advapi32.dll|\
    setupapi.dll|shell32.dll|ws2_32.dll|opengl32.dll|dinput8.dll|\
    msvcrt.dll|ucrtbase.dll|msvcp_win.dll|api-ms-*.dll|ext-ms-*.dll|\
    bcrypt.dll|crypt32.dll|secur32.dll|iphlpapi.dll|psapi.dll|dbghelp.dll|\
    shlwapi.dll|comdlg32.dll|comctl32.dll|rpcrt4.dll|ntdll.dll|\
    powrprof.dll|cfgmgr32.dll|hid.dll|wintrust.dll|uxtheme.dll|dwmapi.dll|\
    winhttp.dll|wininet.dll|dnsapi.dll|mpr.dll|netapi32.dll|userenv.dll|\
    propsys.dll|devobj.dll|win32u.dll|msctf.dll|textinputframework.dll|\
    vulkan-1.dll)
      return 0 ;;
    *) return 1 ;;
  esac
}
# Queue of staged files to inspect, one per line (names may contain spaces).
queue=$(basename "$EXE")
seen=" "
while [ -n "$queue" ]; do
  current=$(printf '%s\n' "$queue" | head -n 1)
  queue=$(printf '%s\n' "$queue" | tail -n +2)
  [ -n "$current" ] || continue
  if [ -f "$DEST/$current" ]; then target="$DEST/$current"; else target="$EXE"; fi
  imports=$("$OBJDUMP" -p "$target" | awk '/DLL Name:/ {print $3}')
  for dll in $imports; do
    lower=$(printf '%s' "$dll" | tr 'A-Z' 'a-z')
    case "$seen" in *" $lower "*) continue ;; esac
    seen="$seen$lower "
    is_system_dll "$dll" && continue
    found=""
    for d in $SEARCH_DIRS; do
      if [ -f "$d/$dll" ]; then found="$d/$dll"; break; fi
    done
    if [ -z "$found" ]; then
      echo "error: runtime DLL $dll (imported by $current) not found in: $SEARCH_DIRS" >&2
      exit 1
    fi
    if [ "$found" != "$DEST/$dll" ]; then
      cp "$found" "$DEST/$dll"
      echo "staged $dll"
    fi
    queue=$(printf '%s\n%s' "$queue" "$dll")
  done
done
