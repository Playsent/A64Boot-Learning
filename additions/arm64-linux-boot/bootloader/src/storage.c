#include "storage.h"
#include "string.h"

/*
    从存储区域中读取数据
    s: 存储区域的描述符
    off: 偏移量
    dst: 目标缓冲区
    n: 要读取的字节数
*/
int storage_read(const struct image_storage *s, uint64_t off, void *dst, size_t n)
{
    if (!s || (!dst && n) || off > s->size || n > s->size - off ||
        s->base > UINT64_MAX - off || n > UINT64_MAX - (s->base + off)) return -1;
    if (n) memcpy(dst, (const void *)(uintptr_t)(s->base + off), n);
    return 0;
}
