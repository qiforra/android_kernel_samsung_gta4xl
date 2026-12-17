#!/bin/bash
# Build the LineageOS gta4xl kernel (4.14) with BakaSU integrated.
#
# Usage: ./build-kernel.sh [extra make targets]
# Requires: clang/LLVM (CLANG_DIR), GNU make, bc, bison, flex, python3.
set -euo pipefail

TOP="$(cd "$(dirname "$0")" && pwd)"
cd "$TOP"

JOBS="${JOBS:-$(nproc)}"
OUT="${OUT:-out}"
TARGETS="${*:-Image dtbs}"
DEFCONFIG="${DEFCONFIG:-exynos9611-gta4xl_defconfig}"

# The BakaSU kernel tree is wired in as drivers/kernelsu. On hosts where git
# cannot create symlinks (e.g. Windows with core.symlinks=false) the checked-out
# entry is a plain file, so recreate the link here.
if [ ! -d drivers/kernelsu ]; then
	rm -f drivers/kernelsu
	ln -s ../KernelSU/kernel drivers/kernelsu
fi

if [ -n "${CLANG_DIR:-}" ]; then
	export PATH="$CLANG_DIR/bin:$PATH"
fi

export ARCH=arm64
export SUBARCH=arm64

echo "== toolchain =="
clang --version | head -n 1
ld.lld --version | head -n 1

echo "== defconfig: $DEFCONFIG =="
make -j"$JOBS" O="$OUT" LLVM=1 LLVM_IAS=1 "$DEFCONFIG"

echo "== olddefconfig =="
make -j"$JOBS" O="$OUT" LLVM=1 LLVM_IAS=1 olddefconfig

grep -E '^CONFIG_(KSU|KSU_MANUAL_HOOK|KSU_TRACEPOINT_HOOK|LOCALVERSION)=' "$OUT/.config" || true

echo "== build: $TARGETS =="
make -j"$JOBS" O="$OUT" LLVM=1 LLVM_IAS=1 $TARGETS

echo "== artifacts =="
ls -l "$OUT/arch/arm64/boot/Image"
ls -l "$OUT/arch/arm64/boot/dts/exynos/exynos9610.dtb"
