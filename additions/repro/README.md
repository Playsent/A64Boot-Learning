# 参考项目复现工作区

以仓库原始提交为代码基线；`arm64-linux-boot/buildroot` 是不完整的源码快照，不能直接构建。上游 `out/` 文件是已提交的产物，不能作为本机重新构建的证据。

`repro/build-linux.sh` 下载并校验固定的 Buildroot 2024.02.11，构建 Linux 6.1.44 和 BusyBox initramfs；输出默认位于 WSL Linux 文件系统 `~/a64boot-repro/output`，可用 `A64_WORK` 更改，`JOBS` 控制并行度。Linux 配置使用该 Buildroot 版本自带的 QEMU AArch64 virt 配置。宿主依赖见 Buildroot 官方文档；尤其需要 `make gcc g++ patch gzip bzip2 unzip cpio rsync bc flex bison wget perl python3 tar xz`。首次构建需要网络、磁盘和时间。

已用独立构建产物验证 QEMU 启动至 Buildroot Shell，并通过串口执行命令。原仓库项目级许可证缺失，保留上游历史和来源；个人学习使用不意味着已获得公开分发授权。

## 原仓库镜像格式的临时打包器

`python3 repro/pack_legacy.py Image kernel.pkg` 生成供原始 `image_validate` 使用的旧格式：512 KiB 头区、固定入口、内核长度和 CRC32，后接原始 Image。打包时检查 ARM64 Image magic、字节序、text_offset 对齐和运行区间；`python3 -m unittest discover -s repro -p 'test_pack_legacy.py' -v` 运行宿主测试。这是兼容原仓库的**过渡格式**，不是最终版本化的内核与 initramfs 联合包，也不代表运行时已有充分边界校验。

## QEMU 布局与冒烟测试

`python3 repro/test-qemu-loader.py` 编译极小裸机程序并验证 QEMU generic loader 从 `0x40100000` 执行、PL011 串口输出。QEMU 10.2.1 的 virt 默认 DTB 占用 `0x40000000–0x40100000`，原链接地址 `0x40080000` 会触发 ROM 区域重叠，故复现布局改为 `0x40100000`；链接脚本限制栈顶不进入 `0x40380000` 的镜像区。冒烟测试不等同于 Bootloader 或 Linux 端到端测试。

完成 Buildroot 后，设置 `CROSS_COMPILE=$A64_WORK/output/host/bin/aarch64-buildroot-linux-gnu-`，运行 `bash repro/build-loader.sh` 和 `bash repro/run-qemu.sh`。启动脚本使用当前固定地址实验布局。Windows/WSL 环境须确保 PATH 不含空格路径，Buildroot 2024.02.11 在 Ubuntu 26.04 的 GCC 15 下 host-m4 构建失败，本机使用 GCC/G++ 14。
实测记录：使用 Linux 6.1.44 的 headers 源码树中的 libfdt 和 Buildroot 交叉工具链重建 Bootloader，在 QEMU 10.2.1 下运行至 `boot: mmu enabled`；未提供镜像时输出校验失败并停机。该测试使用空的 initramfs 占位文件，不代表完整启动成功。

`python3 repro/test-exception.py` 在单独临时目录编译注入 BRK 的 Bootloader，并检查 QEMU 串口异常向量和 ESR/ELR/FAR/SPSR 等诊断；它使用与 `build-loader.sh` 相同的构建依赖。此测试不覆盖所有异常类型或 GDB 调试。
入口支持 QEMU `virtualization=on` 的 EL2→EL1h 切换：配置 HCR_EL2.RW、EL1 定时器访问、CNTVOFF_EL2、SPSR_EL2 和 ELR_EL2；`python3 repro/test-entry.py` 同时验证 EL1 直接入口与 EL2 降级后可启用 MMU。现已通过 `A64_VIRTUALIZATION=on python3 repro/test-boot.py` 验证 EL2 入口降级至 EL1 后完整启动至 Shell，并验证 EL1 可读取递增的物理计数器；该检查不覆盖定时器中断或虚拟计时器。
Bootloader 从 FDT 根节点的 `#address-cells`、`#size-cells` 和 memory 节点 `reg` 读取 RAM，要求一个内存 bank 覆盖固定工作区；`test-entry.py` 包含故意注入 64 MiB 设备树的拒绝测试。当前仍使用固定工作区，不是动态内存分配。
## 端到端实测

在 WSL Ubuntu、QEMU 10.2.1、Buildroot 2024.02.11 和 Linux 6.1.44 下，`python3 repro/test-boot.py` 检查 Bootloader CRC、FDT 修复、Linux init、root 登录及 Shell 命令的唯一输出；`A64_BOOT_LOG` 可指定保存完整串口日志。该链路使用版本化联合包，由 Bootloader 校验并复制内核与 initramfs；该历史链路使用默认的非认证模式；签名认证模式另见下文。构建配置包含静态设备节点表，以避免 initramfs 早期 `/dev/null` 缺失。
旧包在运行时也验证 ARM64 Image 的 magic、字节序、text_offset、文件长度和运行大小，CRC 正确但 Image Header 不合法时仍拒绝启动；当前检查以固定地址区间为边界。
## v1 联合包

`python3 repro/pack_v1.py Image rootfs.cpio bundle.pkg` 生成小端格式：8 字节 magic `A64PKG1\0`、32 位版本及头长度、64 位总长度/内核偏移/内核长度/initramfs 长度、两个 32 位 CRC32，头后依次为 Image 与 cpio。QEMU 将其预加载至 `0x50000000`，Bootloader 限定 128 MiB 来源窗口，核验边界与两个 CRC，验证 ARM64 Image Header 并计算内核目的地址后，再复制内核与 initramfs。此格式 CRC 仅检测意外损坏，不能认证来源。`test-bundle-qemu.py` 验证版本、越界长度、两种 CRC 损坏及重新计算 CRC 的错误 Image magic 均拒绝交接。
## Flash 启动

设置 `A64_LOADER_OUT=$A64_WORK/loader-flash A64_LINKER_SCRIPT=linker-flash.ld` 构建，再设置 `A64_BOOT_FLASH=1` 运行 `repro/test-boot.py`：代码和只读数据从 QEMU pflash 执行，`.data` 从 Flash LMA 复制到 RAM VMA，`.bss` 在 RAM 清零。启动时通过带初值变量验证数据重定位；Flash 和原 RAM 启动模式均已实测到 Shell。QEMU 生成 DTB 时必须使用与实际启动相同的 pflash 配置，否则设备描述与实际硬件不一致，Linux 可能在设备探测时异常。
## Flash 双槽与故障回退

构建：`A64_LOADER_OUT=$A64_WORK/loader-ab A64_LINKER_SCRIPT=linker-flash.ld EXTRA_CFLAGS='-DBOOT_BUNDLE_FLASH -DBOOT_AB' bash repro/build-loader.sh`；然后设置 `A64_LOADER_OUT=$A64_WORK/loader-ab` 并运行 `python3 repro/test-ab-qemu.py`。QEMU pflash0 存放 Bootloader；pflash1 的前、后各 32 MiB 分别为 A、B 槽。每槽独立放一个 v1 联合包。启动固定优先 A，包的边界、CRC 或 ARM64 Image Header 校验失败才尝试 B，均失败则停机；测试覆盖 A 成功、A 损坏回退至 B 并进入 Shell、两槽损坏拒绝交接。

这是**加载前校验失败回退**，没有持久化活动槽、启动次数或用户态成功确认，因此不能从内核启动后崩溃自动回退。CRC 不认证镜像来源；签名验证另行实现。测试脚本构造完整双槽 Flash，普通 `run-qemu.sh` 的 `A64_BUNDLE_FLASH=1` 仍为单槽模式，不能与 `BOOT_AB` 构建混用。

RAM 和单槽 pflash 后端均已实际启动 Buildroot Shell。单槽 Flash 使用 `A64_LOADER_OUT=$A64_WORK/loader-bundle-flash A64_LINKER_SCRIPT=linker-flash.ld EXTRA_CFLAGS=-DBOOT_BUNDLE_FLASH bash repro/build-loader.sh`，然后以相同输出目录设置 `A64_BOOT_FLASH=1 A64_BUNDLE_FLASH=1 python3 repro/test-boot.py`。裸机编译使用 `-mgeneral-regs-only`，避免在未启用 FP/SIMD 的 EL1 意外执行浮点寄存器指令。

## GDB Stub 自动诊断

安装支持 AArch64 的 `gdb-multiarch`，准备好 Buildroot/Linux 构建产物后运行 `python3 repro/test-gdb.py`，可通过 `GDB_MULTIARCH` 指定 GDB 程序。脚本独立构建带符号的 BRK 注入镜像，启动 QEMU `-S -gdb`，在 `exception_handle` 断点读取异常帧，校验 vector、ESR、ELR、SPSR、CurrentEL 并读取 ELR 处机器指令，确认确为 BRK #0。FAR 在该异常中不作为有效故障地址判断。该测试只覆盖 EL1 BRK，不能代替对全部异常的验证。

EL2 验证：先运行 `bash repro/build-loader.sh`，分别运行 `A64_VIRTUALIZATION=off python3 repro/test-boot.py` 和 `A64_VIRTUALIZATION=on python3 repro/test-boot.py`。日志断言实际入口 EL 分别为 1 和 2；后者还检查降级后 CurrentEL=1 的早期计数器检查及 Shell 响应。QEMU 生成 DTB 和执行时使用相同 virtualization 配置。

## 一键构建和回归

在 Ubuntu/WSL 安装 Buildroot 宿主依赖、QEMU AArch64、`gdb-multiarch`、OpenSSL 和 Python `cryptography` 后运行 `bash repro/build-and-test.sh`。可用 `A64_WORK` 指定工作目录、`JOBS` 指定构建并行数；首次运行会下载并构建固定版本 Buildroot、Linux 和工具链，需要网络、空间和较长时间。执行中任一命令失败即停止并返回非零状态，完整终端输出可通过 `2>&1 | tee regression.log` 保存（bash 使用 `set -o pipefail`）。

测试覆盖宿主单测、QEMU PL011、EL1/EL2 到 Shell、错误包注入、内存边界、串口和 GDB 异常、Flash/RAM 组合、Flash A/B。测试采用隔离的 Bootloader 输出目录，清除调用环境中的镜像模式标志；会复用 `A64_WORK` 内已有 Buildroot 源码与输出，故既有目录上的通过不等同于干净环境构建验证。回归还包含签名认证、篡改拒绝和认证 A/B 回退；测试通过不等同硬件安全启动。

## MMU 配置自检

一键回归单独编译 `BOOT_TEST_MMU` 版本，在开启 MMU 后读取 MAIR/SCTLR 和 L1/L2 描述符：检查 RAM、Flash 的恒等映射及 Normal WBWA、UART 的 Device nGnRnE、共享与执行权限，确认未映射区域无有效项，并进行 RAM 读写；handoff 前再次读取 SCTLR，检查 M/C/I 已关闭，随后仍需启动到 Shell。该自检覆盖上述样本映射和寄存器状态，不证明所有地址、硬件 Cache 一致性或各条 TLB/屏障指令的执行顺序。

### 实验性镜像认证

认证构建需 Python `cryptography` 和 OpenSSL：使用 `openssl genpkey -algorithm ED25519 -out private.pem` 及 `openssl pkey -in private.pem -pubout -out public.pem` 创建实验密钥；设置 `A64_PUBLIC_KEY` 为 PEM 公钥、`EXTRA_CFLAGS=-DBOOT_REQUIRE_SIGNATURE`，运行 `repro/build-loader.sh`。设置 `A64_SIGNING_KEY` 为对应私钥运行 `repro/test-boot.py`；脚本自动打包并签名。`repro/build-and-test.sh` 生成临时测试密钥并测试有效签名到 Shell、错误密钥、签名/长度/摘要篡改、修复 CRC 后的内容篡改及未签名降级拒绝。

签名包由 56 字节签名元数据（magic `A64SIG2\0`、版本、头长度、内层长度、内层 v1 的 SHA-256）和 64 字节 Ed25519 签名、完整 v1 包组成。签名覆盖全部元数据；验证签名和哈希后才装载 v1 并校验 CRC。公钥编译进 Bootloader，强制模式不接受未签名 v1；普通构建仍是未认证模式。测试密钥仅供实验。该演示没有硬件信任根、密钥轮换、反回滚或 DMA 防护；验证与复制之间假设镜像存储不被并发修改，不能作为生产安全启动的保证。签名与 A/B 的组合已在 QEMU 验证：有效 A、A 被篡改或使用错误公钥或未签名时回退有效 B，以及两个槽均不可信时停机。

## 内核地址计算

v1 包不指定内核地址。Bootloader 先读取并验证 ARM64 Image 头，以 2 MiB 对齐的预留基址 `0x40400000` 加 `text_offset` 得到入口，检查偏移、文件长度和 `image_size` 不越过 `0x48000000` initramfs 起点，再复制内核；设备树仍须证明整个固定工作区被 RAM 覆盖。老版 BIMG 保持固定入口兼容路径。`build-and-test.sh` 还修改测试 Image 头的 `text_offset` 为 `0x80000`，断言入口 `0x40480000` 并真实启动 Shell；该用例验证装载协议和重定位，不代表测试了所有 Linux 内核配置。

Linux 交接额外使用 `repro/test-handoff-gdb.py` 在内核第一条指令处设硬件断点，分别检查 EL1 与 EL2 入口路径的 x0 为运行时 DTB、x1–x3 为零、PSTATE 为 EL1h 且 DAIF 四位屏蔽；MMU/Cache 状态由另一项自检覆盖。

设备树输入位于 1 MiB 预留窗口，解析前检查 FDT 头及声明总长不超过该窗口；QEMU 注入过大总长、结构块偏移溢出和错误 magic 均会在解析内存布局时拒绝。此检查不证明对任意恶意 FDT 的完整安全性，输入仍应来自可信 QEMU。

## 全新工作目录构建记录

在 WSL Ubuntu 26.04、QEMU 10.2.1、宿主 GCC 14 下，已在空工作目录从网络获取源码并构建 Buildroot 2024.02.11、交叉工具链、Linux 6.1.44 和 initramfs；随后使用该目录产物运行本仓库的一键回归，全部配置测试通过。首次运行在源码构建完成后因运行中的脚本被并发修改而中断，所以该记录不是空目录一次命令不中断通过的证据。构建链接器曾报告 Bootloader ELF 存在 RWX LOAD 段。
