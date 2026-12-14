#!/usr/bin/env bash
# Fetch a fixed Buildroot release and build a real ARM64 Linux + initramfs.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
work=${A64_WORK:-"$HOME/a64boot-repro"}
version=2024.02.11
sha=f0f0a81595f581a64401fe7f051d3d2e3a2203e8a154e95988dd72ccfdf57d4f
archive="$work/buildroot-$version.tar.xz"
src="$work/buildroot-$version"
out="$work/output"
mkdir -p "$work"
if [[ ! -f "$archive" ]]; then
    curl -fL --retry 3 "https://buildroot.org/downloads/buildroot-$version.tar.xz" -o "$archive.tmp"
    mv "$archive.tmp" "$archive"
fi
printf '%s  %s\n' "$sha" "$archive" | sha256sum -c -
if [[ ! -d "$src" ]]; then tar -C "$work" -xf "$archive"; fi
make -C "$src" O="$out" BR2_DEFCONFIG="$repo/repro/a64boot_defconfig" defconfig
make -C "$src" O="$out" -j"${JOBS:-4}"
printf 'Linux: %s\ninitramfs: %s\n' "$out/images/Image" "$out/images/rootfs.cpio"
