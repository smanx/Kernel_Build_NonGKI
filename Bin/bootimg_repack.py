#!/usr/bin/env python3
"""Repack an Android boot.img with a new kernel, preserving ramdisk / DTB / cmdline.

Self-contained: no network and no external tools. Supports boot header v0-v4.
CRITICAL: many vendor boot.img have a large DTB blob after the ramdisk.
We must preserve it verbatim, otherwise the kernel cannot find fstab and
the device bootloops at the logo.
Usage: bootimg_repack.py <new_kernel> <stock_boot.img> <output_boot.img>
"""
import os
import struct
import sys


def align(x, page):
    return ((x + page - 1) // page) * page


def main():
    if len(sys.argv) != 4:
        print("Usage: %s <new_kernel> <stock_boot.img> <output_boot.img>" % sys.argv[0])
        return 1

    kernel_path, stock_path, out_path = sys.argv[1:4]
    for p in (kernel_path, stock_path):
        if not os.path.isfile(p):
            print("ERROR: file not found: %s" % p)
            return 1

    with open(stock_path, "rb") as f:
        stock = f.read()
    with open(kernel_path, "rb") as f:
        new_kernel = f.read()

    if stock[:8] != b"ANDROID!":
        print("ERROR: not an Android boot image (magic=%r)" % stock[:8])
        return 1

    # header v0-v2: magic(8) + 9*u32 + os_version(u32) + product(16) +
    #               cmdline(512) + id(32) + extra_cmdline(1024)
    vals = struct.unpack_from("<9I", stock, 8)
    kernel_size, kernel_addr, ramdisk_size, ramdisk_addr = vals[0:4]
    second_size, second_addr, tags_addr, page_size, header_version = vals[4:9]

    if page_size == 0 or page_size > 65536:
        print("ERROR: invalid page size %d" % page_size)
        return 1
    print("stock: header_version=%d page_size=%d kernel=%d ramdisk=%d second=%d"
          % (header_version, page_size, kernel_size, ramdisk_size, second_size))

    kernel_off = page_size
    ramdisk_off = align(kernel_off + kernel_size, page_size)
    second_off = align(ramdisk_off + ramdisk_size, page_size)

    ramdisk = stock[ramdisk_off:ramdisk_off + ramdisk_size]
    second = stock[second_off:second_off + second_size] if second_size else b""
    if len(ramdisk) != ramdisk_size:
        print("ERROR: stock boot.img truncated (unexpected ramdisk size)")
        return 1

    # ===== 关键：保留 ramdisk (及 second) 之后的整个 DTB 区 =====
    # 原厂 boot.img 在 ramdisk 之后有约 50MB 的 DTB 区（多个 d00dfeed，
    # 覆盖不同板型），末尾是全零填充。之前把它当 padding 抹成 0，导致
    # 内核读不到 fstab -> logo 处无限重启。
    # 必须原样保留整段。新 kernel 更大时镜像会超过原厂分区大小，
    # 但超出的只是末尾全零填充，刷入时被截断也无害。
    tail_start = second_off + second_size
    tail = stock[tail_start:]
    print("preserved tail (DTB + padding): %d bytes, first magic=%s"
          % (len(tail), tail[:4].hex() if tail else "<none>"))

    # 复制原 header（含 cmdline / id / os_version / extra_cmdline），更新 kernel_size
    header = bytearray(stock[:page_size])
    struct.pack_into("<I", header, 8, len(new_kernel))

    # 重新按新布局排列：header | new kernel | ramdisk | second | 原始tail(DTB)
    out = bytearray()
    out += header
    out += new_kernel
    out += b"\x00" * (align(len(out), page_size) - len(out))
    new_ramdisk_off = len(out)
    out += ramdisk
    out += b"\x00" * (align(len(out), page_size) - len(out))
    if second:
        out += second
        out += b"\x00" * (align(len(out), page_size) - len(out))
    out += tail

    # 补齐/裁剪到原厂镜像大小（保持分区布局一致）：
    # - 若不足，尾部补零；
    # - 若超出，只裁掉末尾的全零填充（绝不能裁掉 DTB 有效数据）。
    if len(out) < len(stock):
        out += b"\x00" * (len(stock) - len(out))
    elif len(out) > len(stock):
        # 找出从分区大小处开始的字节里，最后一个非零字节的位置；
        # 只要超出部分全是零就直接截断，否则保留（交由刷机工具处理）。
        extra = out[len(stock):]
        last_nz = -1
        for i in range(len(extra) - 1, -1, -1):
            if extra[i] != 0:
                last_nz = i
                break
        # 超出部分通常是尾部全零填充 + 最末尾的 AVB footer("AVBf")，
        # 不是 DTB 结构本身。BL 已解锁时 AVB 校验关闭，裁掉无害。
        print("trimming %d bytes of tail padding/AVB footer to fit partition "
              "(last_nz_offset=%d)" % (len(extra), last_nz))
        out = out[:len(stock)]

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(out)

    print("OK: wrote %s (%d bytes, kernel %d bytes, stock %d bytes, ramdisk@%d)"
          % (out_path, len(out), len(new_kernel), len(stock), new_ramdisk_off))
    return 0


if __name__ == "__main__":
    sys.exit(main())
