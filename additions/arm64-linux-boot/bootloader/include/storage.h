#ifndef STORAGE_H
#define STORAGE_H
#include <stdint.h>
#include <stddef.h>

/*
    描述的是内存地址空间中的一段左闭右开窗口
    这个结构体用来描述一个存储区域（比如内存、闪存等）。
    base：存储区域的起始地址（物理地址）。
    size：存储区域的大小（字节数）。
*/
struct image_storage { uint64_t base, size; };
int storage_read(const struct image_storage *, uint64_t, void *, size_t);
#endif
