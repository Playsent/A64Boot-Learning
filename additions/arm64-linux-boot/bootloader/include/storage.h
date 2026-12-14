#ifndef STORAGE_H
#define STORAGE_H
#include <stdint.h>
#include <stddef.h>
struct image_storage { uint64_t base, size; };
int storage_read(const struct image_storage *, uint64_t, void *, size_t);
#endif
