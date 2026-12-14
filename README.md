# A64Boot Learning

在 QEMU `virt` 上学习 AArch64 从复位入口到 Linux 用户态的启动过程。这个仓库记录我在参考实现上做的实验、中文注释和复现测试。

## 从哪里读起

- [任务书](任务书.md) 列出了学习目标和验收方法。当前进度和实验范围见[执行架构](additions/docs/执行架构.md)。
- [启动代码补丁](bootloader.patch) 包含 `start.S`、异常向量、PL011 串口和镜像加载等改动。还原后可在 `worktree/arm64-linux-boot/bootloader/src/` 阅读完整文件。
- [Flash 链接脚本](additions/arm64-linux-boot/bootloader/linker-flash.ld) 记录了代码、数据和栈在 Flash 与 RAM 中的布局。
- [复现指南](additions/repro/README.md) 记录了 Buildroot、内核、QEMU 和 GDB 的实验环境与历史测试结果。

## 快速开始

需要 Git、Python 3 和网络连接。建议在 Linux 或 WSL 下运行。

```bash
git clone https://github.com/Playsent/A64Boot-Learning.git
cd A64Boot-Learning
python3 prepare.py
cd worktree
python3 -m unittest discover -s repro -p 'test_pack_*.py' -v
```

`prepare.py` 从 [zyc-zzz 的参考项目](https://github.com/zyc-zzz/-QEMU-virt-AArch64-Linux-Bootloader-/tree/724e473ce368f21626990d7843dd343efaa053b9) 检出固定提交 `724e473`，应用 `bootloader.patch`，再复制 `additions/` 中的新增文件。脚本遇到已有的 `worktree/` 会停止，避免覆盖本地修改。外层仓库忽略该目录。

上面的测试只检查镜像打包。要做完整启动实验，请先按照复现指南准备依赖，再在 `worktree/` 中执行 `bash repro/build-and-test.sh`。上游自带的 Buildroot 快照不完整，构建脚本会另行下载源码。当前学习注释版尚未重新验证完整启动。

## 来源与许可

[MIT 许可证](LICENSE) 适用于本项目的原创代码和文档，包括对参考实现的原创改动。上游项目保留原有权利，未在本仓库重新授权。上游版本选择见[调研记录](additions/docs/开源调研.md)。

第三方代码保留各自声明，详见 [Monocypher](additions/arm64-linux-boot/bootloader/vendor/monocypher/UPSTREAM.txt) 和 [SHA-256](additions/arm64-linux-boot/bootloader/vendor/sha256/PROVENANCE.md)。
