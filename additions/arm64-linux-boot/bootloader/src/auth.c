#include <stdint.h>
#include "storage.h"
#include "string.h"
#include "../vendor/sha256/sha256.h"
#include "../vendor/monocypher/monocypher-ed25519.h"
#include "boot_public_key.h"

/* Signed metadata = magic || version || header size || payload size || SHA256.
 * Verify metadata before trusting payload; never accept an unsigned v1 here. */
int authenticate_bundle(const struct image_storage *source, struct image_storage *inner)
{
    uint8_t hdr[120], digest[32], buf[512];
    uint64_t size = 0, off = 0;
    SHA256_CTX ctx;
    if (storage_read(source, 0, hdr, sizeof(hdr)) ||
        memcmp(hdr, "A64SIG2\0", 8) || hdr[8] != 2 || hdr[9] || hdr[10] || hdr[11] ||
        hdr[12] != 120 || hdr[13] || hdr[14] || hdr[15]) return -20;
    for (unsigned i = 0; i < 8; ++i) size |= (uint64_t)hdr[16 + i] << (8 * i);
    if (size < 56 || size > source->size - sizeof(hdr) ||
        source->base > UINT64_MAX - sizeof(hdr)) return -20;
    if (crypto_ed25519_check(hdr + 56, boot_public_key, hdr, 56)) return -21;
    sha256_init(&ctx);
    while (off < size) {
        size_t n = size - off < sizeof(buf) ? (size_t)(size - off) : sizeof(buf);
        if (storage_read(source, sizeof(hdr) + off, buf, n)) return -20;
        sha256_update(&ctx, buf, n); off += n;
    }
    sha256_final(&ctx, digest);
    if (memcmp(digest, hdr + 24, sizeof(digest))) return -22;
    inner->base = source->base + sizeof(hdr); inner->size = size;
    return 0;
}
