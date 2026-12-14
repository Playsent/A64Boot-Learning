# SHA-256 来源与修改

Brad Conte, https://github.com/B-Con/crypto-algorithms ，提交 `cfbde48414baacf51fc7c74f275190881f037d32`。上游声明见 `UPSTREAM-README.md`。本地修改：将主机专有头文件替换为 `<string.h>`，输入字节先转无符号 WORD 再移位，避免有符号左移未定义行为。用于实验，不声称针对侧信道防护或独立安全审计。
