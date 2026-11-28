# MIRAS — 会衡量自身的技能集

*ZĀL 是创造者，MIRAS 是遗产：留存下来并被继续建造的东西。*

## 核心理念

这里的任何说法都不会因为写下来就被相信。每一个主张都必须通过别人也能运行的检验。若某项技能要求的事情连它自己的工具都做不到，那就是缺陷；有三次改动被记录为结论不足并被刻意放弃。

## 三层的 Live 系统

1. 第一层——结构：BIOS 与 UEFI 双模 ISO。已验证：GRUB 在 QEMU 中启动。
2. 第二层——真实 Linux：内核加 busybox initramfs，进入用户空间。已验证：内核 6.8，干净关机。
3. 第三层——Knoppix 风格：完整的 Debian 根文件系统放在 squashfs 中，只读挂载并用内存覆盖层提供写入。已验证：Debian bookworm 到达 multi-user.target。

## 构建与验证

验证程序会构建镜像，检查 El Torito 目录同时带有 BIOS 与 UEFI 启动映像，再通过串口在 QEMU 中启动，并要求出现标记。没有人启动过的 ISO 只是一个文件，不是 Live CD。

```sh
python3 tools/liveiso/verify.py                 # tier 1
python3 tools/liveiso/verify.py --mode live     # tier 2
sudo tools/liveiso/build_debian_live.sh out.iso # tier 3
```

## 边界

不做病原体或免疫原工程。不做恶意软件。不做自动注册或破解验证码。不碰暗网市场与窃取的数据。不宣称拥有意识。涉及金钱、合同、招聘以及任何发给真实他人的内容，都需要人工批准。
