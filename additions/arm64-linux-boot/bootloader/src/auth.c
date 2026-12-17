/* 引入定长整数类型定义（如 uint8_t、uint64_t、UINT64_MAX），确保跨平台位宽一致 */
#include <stdint.h>
/* 引入存储抽象层接口（struct image_storage 和带溢出检查的 storage_read） */
#include "storage.h"
/* 引入裸机基础库（提供 memcmp，在无 libc 环境下比对魔数和摘要） */
#include "string.h"
/* 引入第三方 SHA-256 哈希库，用于流式计算内层负载的完整摘要 */
#include "../vendor/sha256/sha256.h"
/* 引入 Monocypher Ed25519 验签库，用于校验签名头的合法性 */
#include "../vendor/monocypher/monocypher-ed25519.h"
/* 引入构建时生成的 32 字节 Ed25519 公钥数组（boot_public_key[32]），作为验签信任锚 */
#include "boot_public_key.h"

/* 已签名元数据布局（共 56 字节）= magic(8B) || version(4B) || header_size(4B) || payload_size(8B) || SHA256(32B)。
 * 安全原则：必须先对元数据验签，确认可信后再去信任负载长度和哈希；绝不在此处放行未签名的 v1 包。 */
int authenticate_bundle(const struct image_storage *source, struct image_storage *inner)
{
    /* hdr[120]：存放 120 字节签名包头（56B 元数据 + 64B Ed25519 签名）
     * digest[32]：存放运行时重新计算出的内层负载 SHA-256 摘要
     * buf[512]：流式读取负载时使用的栈上临时分块缓冲区，控制内存占用 */
    uint8_t hdr[120], digest[32], buf[512];
    /* size：从包头解析出的内层负载长度；off：流式计算哈希时的当前读取偏移 */
    uint64_t size = 0, off = 0;
    /* SHA-256 计算上下文结构体，用于分块增量更新哈希状态 */
    SHA256_CTX ctx;

    /* 1. 从存储窗口偏移 0 处安全读取 120 字节包头到 hdr；若存储越界则直接失败
     * 2. 检查 0..7 字节魔数是否为 "A64SIG2\0"（拒绝未签名包或错误格式）
     * 3. 检查 8..11 字节小端 uint32 版本号是否严格等于 2（hdr[8]==2 且高 3 字节为 0）
     * 4. 检查 12..15 字节小端 uint32 头长度是否严格等于 120（hdr[12]==120 且高 3 字节为 0）
     * 任一项不满足即返回错误码 -20（格式/读取错误） */
    if (storage_read(source, 0, hdr, sizeof(hdr)) ||
        memcmp(hdr, "A64SIG2\0", 8) || hdr[8] != 2 || hdr[9] || hdr[10] || hdr[11] ||
        hdr[12] != 120 || hdr[13] || hdr[14] || hdr[15]) return -20;

    /* 按小端字节序（低字节在低地址）将 hdr[16..23] 拼成 64 位无符号整数 size（内层负载长度），
     * 用逐字节移位避免非对齐内存访问和主机大小端差异问题 */
    for (unsigned i = 0; i < 8; ++i) size |= (uint64_t)hdr[16 + i] << (8 * i);

    /* 校验解析出的负载长度与基址边界：
     * 1. size < 56：内层必须至少能容纳 56 字节的 v1 Bundle 包头（A64PKG1\0），否则必为非法包
     * 2. size > source->size - sizeof(hdr)：确保负载不超出外层存储窗口（前面已成功读 120B，故此处减法不会下溢）
     * 3. source->base > UINT64_MAX - sizeof(hdr)：防止后面计算 inner->base 时发生 64 位整数溢出
     * 任一项不满足返回 -20 */
    if (size < 56 || size > source->size - sizeof(hdr) ||
        source->base > UINT64_MAX - sizeof(hdr)) return -20;

    /* 核心防线 1：用编译内置公钥 boot_public_key，校验 hdr+56 处的 64 字节 Ed25519 签名
     * 是否合法签在了前 56 字节元数据（hdr[0..55]）上。
     * 先验签再算哈希的作用：若包头被篡改或伪造，无需对整块大负载跑 SHA-256 即可秒拒（返回 -21） */
    if (crypto_ed25519_check(hdr + 56, boot_public_key, hdr, 56)) return -21;

    /* 初始化 SHA-256 增量哈希上下文，准备校验内层负载的完整性 */
    sha256_init(&ctx);

    /* 从偏移 120（跳过签名头）开始，按最大 512 字节分块流式读取整段负载并计算 SHA-256 */
    while (off < size) {
        /* 计算本次分块读取长度：剩余不足 512 字节时取实际剩余长度，否则取 sizeof(buf) */
        size_t n = size - off < sizeof(buf) ? (size_t)(size - off) : sizeof(buf);
        /* 通过带边界检查的 storage_read 从 source 的 (120 + off) 位置读入 buf，失败返回 -20 */
        if (storage_read(source, sizeof(hdr) + off, buf, n)) return -20;
        /* 将当前读到的 n 字节送入 SHA-256 状态机，并推进偏移 off */
        sha256_update(&ctx, buf, n); off += n;
    }

    /* 结束流式计算，输出最终的 32 字节 SHA-256 摘要到 digest */
    sha256_final(&ctx, digest);

    /* 核心防线 2：将实际算出的 digest 与已通过 Ed25519 验签保护的 hdr+24 期望摘要比对；
     * 若不一致说明内层负载在签名后被篡改或损坏，返回 -22 */
    if (memcmp(digest, hdr + 24, sizeof(digest))) return -22;

    /* 验签与完整性校验全部通过：剥掉外层 120 字节签名头，将内层 v1 Bundle 的窗口范围写入 inner，
     * 供后续 bundle_load_v1(&inner, ...) 安全解析并搬运到运行内存 */
    inner->base = source->base + sizeof(hdr); inner->size = size;

    /* 返回 0 表示外层签名包认证成功 */
    return 0;
}