#!/bin/bash
# Boot Image Repacking Script
# Uses AOSP unpack_bootimg.py + mkbootimg.py to replace the kernel while
# preserving the stock ramdisk, cmdline, header version and page size.
#
# Usage: pack-boot-image.sh <kernel_image> <stock_boot.img> <output_boot.img>

set -e

KERNEL_IMAGE="${1:-}"
BOOT_IMAGE="${2:-}"
OUTPUT_IMAGE="${3:-}"

echo "=== Boot Image Repacking ==="
echo "Kernel image:  $KERNEL_IMAGE"
echo "Stock boot:    $BOOT_IMAGE"
echo "Output boot:   $OUTPUT_IMAGE"

if [ -z "$KERNEL_IMAGE" ] || [ -z "$BOOT_IMAGE" ] || [ -z "$OUTPUT_IMAGE" ]; then
    echo "ERROR: Missing required parameters"
    echo "Usage: $0 <kernel_image> <stock_boot.img> <output_boot.img>"
    exit 1
fi

KERNEL_IMAGE=$(realpath "$KERNEL_IMAGE")
BOOT_IMAGE=$(realpath "$BOOT_IMAGE")
OUTPUT_IMAGE=$(realpath -m "$OUTPUT_IMAGE")

for f in "$KERNEL_IMAGE" "$BOOT_IMAGE"; do
    if [ ! -f "$f" ]; then
        echo "ERROR: File not found: $f"
        exit 1
    fi
done

# 下载 AOSP 的 boot 工具（Python 脚本，无需编译）
TOOLS_DIR=$(mktemp -d)
WORK_DIR=$(mktemp -d)
trap 'rm -rf "$TOOLS_DIR" "$WORK_DIR"' EXIT

MKBOOTIMG_BASE="https://android.googlesource.com/platform/system/tools/mkbootimg/+/refs/heads/main"
echo "Downloading AOSP boot tools..."
curl -fLSs "$MKBOOTIMG_BASE/unpack_bootimg.py?format=TEXT" | base64 -d > "$TOOLS_DIR/unpack_bootimg.py"
curl -fLSs "$MKBOOTIMG_BASE/mkbootimg.py?format=TEXT" | base64 -d > "$TOOLS_DIR/mkbootimg.py"

if [ ! -s "$TOOLS_DIR/unpack_bootimg.py" ] || [ ! -s "$TOOLS_DIR/mkbootimg.py" ]; then
    echo "ERROR: Failed to download AOSP boot tools"
    exit 1
fi
chmod +x "$TOOLS_DIR/unpack_bootimg.py" "$TOOLS_DIR/mkbootimg.py"

# 解包：--format mkbootimg 会同时把 kernel/ramdisk 等解到 $WORK_DIR，并打印重建参数
echo "Unpacking stock boot image..."
python3 "$TOOLS_DIR/unpack_bootimg.py" \
    --boot_img "$BOOT_IMAGE" \
    --out "$WORK_DIR" \
    --format mkbootimg > "$WORK_DIR/mkbootimg.args"

if [ ! -s "$WORK_DIR/mkbootimg.args" ]; then
    echo "ERROR: Failed to unpack boot image"
    exit 1
fi
echo "Source boot image args:"
cat "$WORK_DIR/mkbootimg.args"
echo ""

# 只替换 kernel，ramdisk / cmdline / header 全部保留
cp "$KERNEL_IMAGE" "$WORK_DIR/kernel"

echo "Repacking boot image..."
python3 - "$WORK_DIR/mkbootimg.args" "$TOOLS_DIR/mkbootimg.py" "$OUTPUT_IMAGE" <<'PY'
import shlex
import subprocess
import sys

args_file, tool, out_img = sys.argv[1:4]
with open(args_file, "r", encoding="utf-8") as fh:
    fmt = fh.read().strip()

cmd = [sys.executable, tool] + shlex.split(fmt) + ["-o", out_img]
print("Running:", " ".join(shlex.quote(c) for c in cmd))
sys.exit(subprocess.run(cmd).returncode)
PY

if [ -s "$OUTPUT_IMAGE" ]; then
    echo "Boot image repacked successfully: $OUTPUT_IMAGE"
    ls -lh "$OUTPUT_IMAGE"
else
    echo "ERROR: Failed to repack boot image"
    exit 1
fi

echo "Boot image repacking complete!"
