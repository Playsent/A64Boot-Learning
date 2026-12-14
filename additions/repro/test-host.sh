#!/usr/bin/env bash
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cc -std=c11 -Wall -Wextra -Werror -O2 \
  -I"$repo/arm64-linux-boot/bootloader/include" \
  "$repo/repro/tests/image_test.c" "$repo/arm64-linux-boot/bootloader/src/image.c" "$repo/arm64-linux-boot/bootloader/src/storage.c" -o "$tmp/image_test"
"$tmp/image_test"
cc -std=c11 -Wall -Wextra -Werror -O2 -I"$repo/arm64-linux-boot/bootloader/include" \
  "$repo/repro/tests/storage_test.c" "$repo/arm64-linux-boot/bootloader/src/storage.c" -o "$tmp/storage_test"
"$tmp/storage_test"
cc -std=c11 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=undefined \
  -I"$repo/arm64-linux-boot/bootloader/vendor/sha256" \
  "$repo/repro/tests/sha256_test.c" "$repo/arm64-linux-boot/bootloader/vendor/sha256/sha256.c" -o "$tmp/sha256_test"
"$tmp/sha256_test"
cc -std=c11 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=undefined \
  -I"$repo/arm64-linux-boot/bootloader/vendor/monocypher" \
  "$repo/repro/tests/ed25519_test.c" "$repo/arm64-linux-boot/bootloader/vendor/monocypher/monocypher.c" \
  "$repo/arm64-linux-boot/bootloader/vendor/monocypher/monocypher-ed25519.c" -o "$tmp/ed25519_test"
"$tmp/ed25519_test"
python3 -m unittest discover -s "$repo/repro" -p 'test_pack_*.py' -v
