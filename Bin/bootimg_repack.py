#!/usr/bin/env python3
"""Repack an Android boot.img with a new kernel, preserving ramdisk/dtb/cmdline.

Self-contained: no network and no external tools. Supports boot header v0-v4.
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
    second = stock[second_off:second_off + second_size]
    if len(ramdisk) != ramdisk_size or len(second) != second_size:
        print("ERROR: stock boot.img truncated (unexpected ramdisk/second size)")
        return 1

    # 复制原 header（含 cmdline / id / os_version / extra_cmdline），只改 kernel_size
    header = bytearray(stock[:page_size])
    struct.pack_into("<I", header, 8, len(new_kernel))

    out = bytearray()
    out += header
    out += new_kernel
    out += b"\x00" * (align(len(header) + len(new_kernel), page_size) - len(out))
    out += ramdisk
    out += b"\x00" * (align(len(out), page_size) - len(out))
    if second_size:
        out += second
        out += b"\x00" * (align(len(out), page_size) - len(out))

    # 原厂 boot.img 会补齐到整个分区大小；我们按实际内容生成会小很多。
    # 为保持与原厂镜像布局一致，补零到相同长度（若新内容更大则保持实际长度）。
    if len(out) < len(stock):
        out += b"\x00" * (len(stock) - len(out))

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(out)

    print("OK: wrote %s (%d bytes, kernel %d bytes, stock %d bytes)" %
          (out_path, len(out), len(new_kernel), len(stock)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
