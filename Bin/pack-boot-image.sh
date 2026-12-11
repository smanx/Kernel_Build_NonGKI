#!/bin/bash
# Boot Image Repacking Script
# Replaces the kernel inside a stock boot.img while preserving ramdisk,
# dtb, cmdline and header fields. Uses the self-contained Python tool
# Bin/bootimg_repack.py (no network, no magiskboot needed).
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
    [ -f "$f" ] || { echo "ERROR: File not found: $f"; exit 1; }
done

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
python3 "$SCRIPT_DIR/bootimg_repack.py" "$KERNEL_IMAGE" "$BOOT_IMAGE" "$OUTPUT_IMAGE"

[ -s "$OUTPUT_IMAGE" ] || { echo "ERROR: boot.img was not produced"; exit 1; }
ls -lh "$OUTPUT_IMAGE"
echo "Boot image repacking complete!"
