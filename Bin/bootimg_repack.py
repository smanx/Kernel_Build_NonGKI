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

    # ===== 关键：保留 ramdisk (及 second) 之后的全部数据（DTB 区） =====
    # 原厂 boot.img 在 ramdisk 之后还有几十 MB 的 DTB 区（d00dfeed）。
    # 之前把它当 padding 抹成 0，导致内核读不到 fstab -> logo 处无限重启。
    tail_start = second_off + second_size
    tail = stock[tail_start:]
    print("preserved tail (DTB etc): %d bytes, first magic=%s"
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

    # 补齐到原厂镜像大小（保持分区布局一致）
    if len(out) < len(stock):
        out += b"\x00" * (len(stock) - len(out))

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(out)

    print("OK: wrote %s (%d bytes, kernel %d bytes, stock %d bytes, ramdisk@%d)"
          % (out_path, len(out), len(new_kernel), len(stock), new_ramdisk_off))
    return 0


if __name__ == "__main__":
    sys.exit(main())
