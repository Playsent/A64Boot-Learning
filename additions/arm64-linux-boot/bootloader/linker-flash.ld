/*
    这个文件是链接文件，给链接器看的文件。
    它规定：程序里的代码、常量、变量和栈空间，应该安排在什么地址。

    start.S、各个 .c 文件
        │ 编译、汇编
        ▼
        多个 .o 目标文件
        │
        │ 链接器按照 linker.ld 的规则拼装
        ▼
        最终程序
*/

ENTRY(_start)   # 程序的入口地址 源地址在启动文件start.S内
/*
    给链接器画出可用的地址地图。
    格式： 区域名字（属性）: 起始地址 = ……，区域大小 = ……
    FLASH的边界为：0x00000000 ～ 0x03ffffff
    RAM的边界为：0x40100000 ～ 0x4037ffff
*/
MEMORY {        
    FLASH (rx) : ORIGIN = 0x00000000, LENGTH = 64M
    RAM (rwx)  : ORIGIN = 0x40100000, LENGTH = 0x280000
}

# 上面可用内存都指出来，下面内容进行分配。
SECTIONS {
    /*
        在链接脚本里，*(...) 的语法是 文件通配符(输入段名)：
        - 括号外面的 * 表示所有参与链接的 .o 目标文件。
        - 括号里面表示要从这些 .o 文件中抓取哪些段（section），并按先后顺序拼进最终的 .text 输出段里。
        .text段一般是存放代码的。

        1. *(.text.boot)
        - 是什么：收集所有 .o 文件里，名字叫 .text.boot 的代码段。
        - 起什么作用：强制把启动代码排在最前面。
          通常在启动汇编（如 start.S）里会专门写 .section .text.boot 来放 _start 入口代码。
          把它写在最前面，就能确保 _start 一定位于 FLASH（或代码段）的起始地址，CPU 上电或跳转过来时第一条指令执行的就是它，不会因为编译/链接文件顺序变化而错位。

        2. *(.text*)
        - 是什么：收集所有 .o 文件里，名字以 .text 开头的所有代码段（* 是通配符，能匹配 .text、.text.main、.text.xxx 等；
          开启 -ffunction-sections 时每个函数都会单独生成 .text.函数名）。
        - 起什么作用：把剩下的所有普通代码紧跟在启动代码后面，统一打包进最终的 .text 段。（已经被上面 *(.text.boot) 收走的段不会重复收录。）

        末尾的 > FLASH 表示：把这一段代码安排进前面定义的 FLASH 区域。
    */ 
    .text : { *(.text.boot) *(.text*) } > FLASH
    /*
        .text 结尾和 .rodata 开头之间偶尔会补几个字节的空隙 padding
        .rodata段一般是存放只读数据的
        末尾的 > FLASH 表示：把这一段只读数据排在text代码段后面，安排进前面定义的 FLASH 区域。
    */
    .rodata : { *(.rodata*) } > FLASH
    /*
        .data段一般是存放已初始化数据的， ALIGN(8) 表示把 .data 段的起始地址对齐到 8 字节边界。
        *(.data*) 前面都说了两个相同的例子了，这个就不说了。
        __data_start = .; 和 __data_end = .; 是给程序员看的符号，表示 .data 段的起始和结束地址。
        > RAM（运行地址 VMA）：告诉链接器，程序运行起来之后，这些变量在 RAM 里。因为变量需要被修改，而 FLASH 是只读的，所以运行时必须在 RAM 里读写。
        AT > FLASH（加载地址 LMA）：告诉链接器，烧录镜像/断电保存时，这些变量的初始值（比如 10）先打包存在 FLASH 里（紧挨着 .rodata 后面）。
        因为 RAM 断电就清空了，初始值只能先存在 FLASH 中。
    */
    .data : ALIGN(8) {
        __data_start = .;
        *(.data*)
        __data_end = .;
    } > RAM AT > FLASH
    # 获取 .data 段在 FLASH 中的起始地址，给程序员看的符号
    __data_load_start = LOADADDR(.data);
    /*
        .bss段一般是存放未初始化数据的， 所以都初始化0
        NOLOAD 的意思是告诉链接器：这个段不需要被写进最终的镜像/固件文件里，加载程序时也不用从外部把它读进内存。
        *(COMMON) 是收集所有 COMMON 段的变量。COMMON 段是 GCC 的一个特性，编译器会把未初始化的全局变量放在 COMMON 段里。
    */
    .bss (NOLOAD) : ALIGN(8) {
        __bss_start = .;
        *(.bss*) *(COMMON)
        . = ALIGN(8);
        __bss_end = .;
    } > RAM
    /*
        .stack段一般是存放栈空间的， ALIGN(16) 表示把 .stack 段的起始地址对齐到 16 字节边界。
        一般我们栈顶都是在 RAM 的高地址，栈空间是从高地址向低地址增长的
        所以这里先把 .stack 段的起始地址对齐到 16 字节边界，然后再加上 0x10000（64KB）作为栈空间的大小。
    */
    .stack (NOLOAD) : ALIGN(16) {
        . += 0x10000;
        __stack_top = .;
    } > RAM
    # 它的作用就是防越界保护：万一以后往 bootloader 里加了太多代码、大数组或把栈调太大，
      导致结束地址超过了 0x40380000，链接阶段就能立刻报错提醒你，避免运行时悄悄把后面的镜像数据给覆盖踩坏。
    ASSERT(__stack_top <= 0x40380000, "bootloader RAM overlaps image window")
}
