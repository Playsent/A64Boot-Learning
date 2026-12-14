#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "storage.h"
int main(void) {
    unsigned char src[] = {1,2,3,4}, dst[4] = {0};
    struct image_storage s = {(uint64_t)(uintptr_t)src, sizeof(src)};
    assert(!storage_read(&s, 1, dst, 2) && dst[0] == 2 && dst[1] == 3);
    assert(!storage_read(&s, 4, 0, 0));
    assert(storage_read(&s, 4, dst, 1));
    assert(storage_read(&s, UINT64_MAX, dst, 1));
    s.base = UINT64_MAX; s.size = 4;
    assert(storage_read(&s, 1, dst, 1));
    puts("storage bounds: PASS");
}
