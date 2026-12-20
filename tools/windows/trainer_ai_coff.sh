#!/bin/sh
# Windows variant of tools/macos/trainer_ai_macho.sh: the trainer AI script is
# pure data with no relocations, so assemble it as ELF with arm-none-eabi-as
# (same little-endian 32-bit layout), take its .text bytes, and wrap them in a
# COFF object that defines gTrainerAITable at the same offset. x86_64 COFF
# symbols carry no leading underscore (unlike Mach-O's _gTrainerAITable).
# usage: trainer_ai_coff.sh <script.ss> <out.o> <enumproc> -- <cc...> -- <include dir>...
set -e
in=$1 out=$2 enumproc=$3; shift 3
[ "$1" = "--" ] && shift
cc=""
while [ $# -gt 0 ] && [ "$1" != "--" ]; do cc="$cc $1"; shift; done
[ "$1" = "--" ] && shift
incs=""; for d in "$@"; do incs="$incs -I $d"; done
tmp=$(mktemp -d "${TMPDIR:-/tmp}/trainer_ai.XXXXXX"); trap 'rm -rf "$tmp"' EXIT
"$enumproc" < "$in" | arm-none-eabi-gcc -x assembler-with-cpp $incs -c -o "$tmp/elf.o" -
if [ -n "$(arm-none-eabi-readelf -r "$tmp/elf.o" | grep -v 'no relocations')" ]; then echo "trainer_ai_coff.sh: the script has relocations; this conversion cannot keep them" >&2; exit 1; fi
off=$(arm-none-eabi-nm "$tmp/elf.o" | awk '$3 == "gTrainerAITable" { print $1 }')
[ -n "$off" ] || { echo "trainer_ai_coff.sh: no gTrainerAITable" >&2; exit 1; }
arm-none-eabi-objcopy -O binary -j .text "$tmp/elf.o" "$tmp/script.bin"
# .incbin needs a path the assembler can open; use forward slashes (MinGW
# accepts them) and escape backslashes for the string literal.
bin=$(printf '%s' "$tmp/script.bin" | sed 's/\\/\//g')
# MSYS translates command-line arguments, but not paths inside assembly.
if command -v cygpath >/dev/null 2>&1; then bin=$(cygpath -am "$tmp/script.bin"); fi
cat > "$tmp/wrap.s" <<WRAP
    .section .rdata,"dr"
    .balign 4
Ltrainer_ai_start:
    .incbin "$bin"
    .globl gTrainerAITable
    .set gTrainerAITable, Ltrainer_ai_start + 0x$off
WRAP
# shellcheck disable=SC2086
$cc -c "$tmp/wrap.s" -o "$out"
