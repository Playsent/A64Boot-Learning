/* RFC 8032 section 7.1: empty-message test vector and negative cases. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "monocypher-ed25519.h"
static int hex(uint8_t *out, const char *s, size_t n) {
    for (size_t i = 0; i < n; i++) { unsigned x; if (sscanf(s + 2*i, "%2x", &x) != 1) return -1; out[i] = (uint8_t)x; } return 0;
}
int main(void) {
    uint8_t pub[32], sig[64], msg = 1;
    hex(pub, "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", 32);
    hex(sig, "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555f"
             "b8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b", 64);
    if (crypto_ed25519_check(sig, pub, &msg, 0) != 0) return 1;
    if (crypto_ed25519_check(sig, pub, &msg, 1) == 0) return 2;
    sig[0] ^= 1;
    if (crypto_ed25519_check(sig, pub, &msg, 0) == 0) return 3;
    sig[0] ^= 1; pub[0] ^= 1;
    if (crypto_ed25519_check(sig, pub, &msg, 0) == 0) return 4;
    puts("Ed25519 RFC 8032 vector and rejection tests passed");
    return 0;
}

