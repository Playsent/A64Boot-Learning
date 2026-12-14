#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include "image.h"
#include "platform.h"

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); return 1; } } while (0)
int main(void)
{
    size_t span = IMAGE_HEADER_SIZE + 4096;
    void *region = mmap((void *)BOOT_IMAGE_ADDR, span, PROT_READ | PROT_WRITE,
                        MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
    boot_image_header_t *h = region;
    uint8_t *payload;
    uint64_t entry = 0, size = 0;
    uint32_t crc = 0;
    CHECK(region != MAP_FAILED);
    payload = (uint8_t *)region + IMAGE_HEADER_SIZE;
    memcpy(payload, "123456789", 9);
    CHECK(image_crc32_region(KERNEL_LOAD_ADDR, 9) == 0xcbf43926U);
    memset(payload, 0, 128);
    payload[16] = 128; /* image_size */
    payload[56] = 'A'; payload[57] = 'R'; payload[58] = 'M'; payload[59] = 0x64;
    h->magic = BOOT_IMAGE_MAGIC;
    h->header_size = IMAGE_HEADER_SIZE;
    h->kernel_entry = KERNEL_LOAD_ADDR;
    h->kernel_size = 128;
    h->kernel_crc32 = image_crc32_region(KERNEL_LOAD_ADDR, 128);
    CHECK(image_select_location(payload, 128, &entry) == 0 && entry == KERNEL_LOAD_ADDR);
    payload[10] = 8; /* text_offset = 0x80000 */
    CHECK(image_select_location(payload, 128, &entry) == 0 && entry == KERNEL_LOAD_ADDR + 0x80000);
    CHECK(image_select_location(payload, INITRD_LOAD_ADDR - entry + 1, &entry) == -8);
    memset(payload + 8, 0xff, 8);
    CHECK(image_select_location(payload, 128, &entry) == -8);
    memset(payload + 8, 0, 8);
    CHECK(image_select_location(payload, 128, NULL) == -8);
    CHECK(image_validate(BOOT_IMAGE_ADDR, &entry, &size) == 0);
    CHECK(entry == KERNEL_LOAD_ADDR && size == 128);
    payload[0] ^= 1;
    CHECK(image_validate(BOOT_IMAGE_ADDR, &entry, &size) == -6);
    payload[0] ^= 1;
    payload[56] = 0;
    h->kernel_crc32 = image_crc32_region(KERNEL_LOAD_ADDR, 128);
    CHECK(image_validate(BOOT_IMAGE_ADDR, &entry, &size) == -8);
    payload[56] = 'A';
    payload[24] = 1;
    CHECK(image_validate_arm64(KERNEL_LOAD_ADDR, 128) == -8);
    payload[24] = 0;
    payload[16] = 0;
    CHECK(image_validate_arm64(KERNEL_LOAD_ADDR, 128) == -8);
    payload[16] = 128;
    CHECK(image_validate_arm64(KERNEL_LOAD_ADDR, 63) == -8);
    payload[10] = 8; /* incompatible text_offset */
    CHECK(image_validate_arm64(KERNEL_LOAD_ADDR, 128) == -8);
    payload[10] = 0;
    h->kernel_size = UINT64_MAX;
    CHECK(image_validate(BOOT_IMAGE_ADDR, &entry, &size) == -5);
    h->kernel_size = INITRD_LOAD_ADDR - KERNEL_LOAD_ADDR + 1;
    CHECK(image_parse_header(BOOT_IMAGE_ADDR, &entry, &size, &crc) == -5);
    h->kernel_size = 9;
    h->reserved = 1;
    CHECK(image_parse_header(BOOT_IMAGE_ADDR, &entry, &size, &crc) == -5);
    CHECK(image_parse_header(0, &entry, &size, &crc) == -7);
    CHECK(image_parse_header(BOOT_IMAGE_ADDR, NULL, &size, &crc) == -7);
    CHECK(munmap(region, span) == 0);
    puts("legacy image validation: PASS");
    return 0;
}
