#!/usr/bin/env bash
# Build pinned Linux/Buildroot and exercise all supported QEMU boot paths.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$repo"
export A64_WORK=${A64_WORK:-"$HOME/a64boot-repro"}
# Use isolated output paths and ignore caller's test-mode flags; never reuse an
# accidentally fault-injected or differently linked bootloader.
unset EXTRA_CFLAGS A64_LOADER_OUT A64_LINKER_SCRIPT A64_BOOT_FLASH A64_BUNDLE_FLASH A64_VIRTUALIZATION A64_INITRAMFS A64_TEST_MMU A64_KERNEL A64_EXPECT_KERNEL_ENTRY A64_TEST_SIGNED_AB A64_SIGNING_KEY A64_PUBLIC_KEY
export CROSS_COMPILE=${CROSS_COMPILE:-"$A64_WORK/output/host/bin/aarch64-buildroot-linux-gnu-"}
step() { printf '\n===== %s =====\n' "$1"; shift; "$@"; }
step 'Build Linux and rootfs' bash repro/build-linux.sh
step 'Host unit tests' bash repro/test-host.sh
step 'QEMU basic PL011' python3 repro/test-qemu-loader.py
step 'Build RAM loader' env A64_LOADER_OUT="$A64_WORK/test-loader-ram" bash repro/build-loader.sh
export A64_LOADER_OUT="$A64_WORK/test-loader-ram"
step 'RAM entry EL1 to shell' env A64_VIRTUALIZATION=off python3 repro/test-boot.py
# Preserve Image instructions but vary its load offset; the kernel is relocatable.
dynamic_image="$A64_WORK/Image-offset-80000"
python3 - "$A64_WORK/output/images/Image" "$dynamic_image" <<'PYIMAGE'
import pathlib, struct, sys
image = bytearray(pathlib.Path(sys.argv[1]).read_bytes())
struct.pack_into('<Q', image, 8, 0x80000)
pathlib.Path(sys.argv[2]).write_bytes(image)
PYIMAGE
step 'Image text_offset load to shell' env A64_KERNEL="$dynamic_image" A64_EXPECT_KERNEL_ENTRY=0000000040480000 python3 repro/test-boot.py
step 'RAM entry EL2 to shell' env A64_VIRTUALIZATION=on python3 repro/test-boot.py
step 'Build MMU diagnostic loader' env A64_LOADER_OUT="$A64_WORK/test-loader-mmu" EXTRA_CFLAGS=-DBOOT_TEST_MMU bash repro/build-loader.sh
step 'MMU attributes and handoff to shell' env A64_LOADER_OUT="$A64_WORK/test-loader-mmu" A64_TEST_MMU=1 python3 repro/test-boot.py
step 'Malformed image injection'  python3 repro/test-bundle-qemu.py
step 'Entry and memory-boundary checks' python3 repro/test-entry.py
step 'Exception UART diagnostics' python3 repro/test-exception.py
step 'GDB exception inspection' python3 repro/test-gdb.py
step 'GDB Linux handoff registers' python3 repro/test-handoff-gdb.py
step 'Build flash loader' env A64_LOADER_OUT="$A64_WORK/test-loader-flash" A64_LINKER_SCRIPT=linker-flash.ld bash repro/build-loader.sh
step 'Flash loader with RAM bundle' env A64_LOADER_OUT="$A64_WORK/test-loader-flash" A64_BOOT_FLASH=1 python3 repro/test-boot.py
step 'Build flash bundle loader' env A64_LOADER_OUT="$A64_WORK/test-loader-flash-bundle" A64_LINKER_SCRIPT=linker-flash.ld EXTRA_CFLAGS=-DBOOT_BUNDLE_FLASH bash repro/build-loader.sh
step 'Flash loader with flash bundle' env A64_LOADER_OUT="$A64_WORK/test-loader-flash-bundle" A64_BOOT_FLASH=1 A64_BUNDLE_FLASH=1 python3 repro/test-boot.py
step 'Build A/B loader' env A64_LOADER_OUT="$A64_WORK/test-loader-ab" A64_LINKER_SCRIPT=linker-flash.ld EXTRA_CFLAGS='-DBOOT_BUNDLE_FLASH -DBOOT_AB' bash repro/build-loader.sh
step 'Flash A/B validation and fallback' env A64_LOADER_OUT="$A64_WORK/test-loader-ab" python3 repro/test-ab-qemu.py
# Ephemeral test-only key; never use it as a production trust anchor.
keydir=$(mktemp -d)
trap 'rm -rf -- "$keydir"' EXIT
openssl genpkey -algorithm ED25519 -out "$keydir/private.pem"
openssl pkey -in "$keydir/private.pem" -pubout -out "$keydir/public.pem"
export A64_SIGNING_KEY="$keydir/private.pem" A64_PUBLIC_KEY="$keydir/public.pem"
step 'Build signature-required loader' env A64_LOADER_OUT="$A64_WORK/test-loader-signed" EXTRA_CFLAGS=-DBOOT_REQUIRE_SIGNATURE bash repro/build-loader.sh
step 'Authenticated bundle to shell' env A64_LOADER_OUT="$A64_WORK/test-loader-signed" python3 repro/test-boot.py
step 'Authentication rejection tests' env A64_LOADER_OUT="$A64_WORK/test-loader-signed" python3 repro/test-auth-qemu.py
step 'Build authenticated A/B flash loader' env A64_LOADER_OUT="$A64_WORK/test-loader-signed-ab" A64_LINKER_SCRIPT=linker-flash.ld EXTRA_CFLAGS='-DBOOT_BUNDLE_FLASH -DBOOT_AB -DBOOT_REQUIRE_SIGNATURE' bash repro/build-loader.sh
step 'Authenticated A/B selection and fallback' env A64_LOADER_OUT="$A64_WORK/test-loader-signed-ab" A64_TEST_SIGNED_AB=1 python3 repro/test-ab-qemu.py
printf '\n===== All configured build and regression tests passed =====\n'
