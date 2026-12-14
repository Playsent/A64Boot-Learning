#!/usr/bin/env bash
# Build reference sources against libfdt from the exact Linux build tree.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
work=${A64_WORK:-"$HOME/a64boot-repro"}
out=${A64_LOADER_OUT:-"$work/loader"}
initrd=${A64_INITRAMFS:-"$work/output/images/rootfs.cpio"}
kernel_dir=${A64_LINUX_DIR:-}
if [[ -z "$kernel_dir" ]]; then
    shopt -s nullglob
    candidates=()
    for dir in "$work"/output/build/linux-[0-9]*; do
        [[ -f "$dir/arch/arm64/boot/Image" ]] && candidates+=("$dir")
    done
    if ((${#candidates[@]} != 1)); then
        echo "Expected exactly one Linux build directory, found ${#candidates[@]}; set A64_LINUX_DIR" >&2
        exit 1
    fi
    kernel_dir=${candidates[0]}
fi
[[ -f "$kernel_dir/scripts/dtc/libfdt/fdt.c" && -f "$initrd" ]] || {
    echo 'Linux libfdt source or initramfs is missing; build Linux/Buildroot first' >&2
    exit 1
}
mkdir -p "$out/generated" "$out/obj"
kernel_dir=$(cd -- "$kernel_dir" && pwd)
initrd=$(realpath -- "$initrd")
out=$(cd -- "$out" && pwd)
if [[ ${EXTRA_CFLAGS:-} == *-DBOOT_REQUIRE_SIGNATURE* ]]; then
    [[ -n ${A64_PUBLIC_KEY:-} ]] || { echo 'A64_PUBLIC_KEY is required for signature mode' >&2; exit 1; }
    python3 "$repo/repro/sign_bundle.py" public-header "$A64_PUBLIC_KEY" "$out/generated/boot_public_key.h"
fi
# Override all generated paths: upstream checked in prebuilt objects and a generated header.
make -B -C "$repo/arm64-linux-boot/bootloader" \
    LINUX_BUILD_DIR="$kernel_dir" INITRAMFS_FILE="$initrd" LINKER_SCRIPT="${A64_LINKER_SCRIPT:-linker.ld}" \
    GEN_DIR="$out/generated" OUT="$out/obj" EXTRA_CFLAGS="${EXTRA_CFLAGS:-}" \
    CROSS_COMPILE="${CROSS_COMPILE:-$work/output/host/bin/aarch64-buildroot-linux-gnu-}"
printf 'Rebuilt bootloader: %s\n' "$out/obj/bootloader.bin"
