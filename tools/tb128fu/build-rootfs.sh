#!/bin/bash
# Build an Android sparse ext4 image without altering the source rootfs.
set -euo pipefail
if [[ $# != 2 ]]; then
    echo "Usage: $0 ROOTFS OUTPUT.sparse.img" >&2
    exit 1
fi
source_dir=$(realpath -- "$1")
output=$(realpath -m -- "$2")
mkdir -p "$(dirname "$output")"
size_gib=${ROOTFS_SIZE_GIB:-12}
[[ $size_gib =~ ^[0-9]+$ ]]
test -f "$source_dir/etc/fstab"
test ! -e "$output"
stage=$(mktemp -d "$(dirname "$output")/rootfs-build.XXXXXX")
raw="$stage/rootfs.ext4"
roundtrip="$stage/roundtrip.ext4"
priv=()
if [[ $EUID != 0 ]]; then
    priv=(sudo -n)
fi
# Do not accidentally copy a live /proc, /sys or bound host filesystem.
while IFS= read -r mounted; do
    case "$mounted" in
        "$source_dir"/*) echo "Unmount $mounted before building" >&2; exit 1 ;;
    esac
done < <(findmnt -rn -o TARGET)
truncate -s "${size_gib}G" "$raw"
"${priv[@]}" mkfs.ext4 -F -b 4096 -m 0 -L ubuntu-rootfs \
    -E lazy_itable_init=0,lazy_journal_init=0 -d "$source_dir" "$raw" \
    > "$stage/mkfs.log" 2>&1
e2fsck -fn "$raw" > "$stage/fsck.log" 2>&1
img2simg "$raw" "$output" 4096
simg2img "$output" "$roundtrip"
cmp "$raw" "$roundtrip"
e2fsck -fn "$roundtrip" > "$stage/roundtrip-fsck.log" 2>&1
(cd "$(dirname "$output")" && sha256sum "$(basename "$output")" > "$(basename "$output").sha256")
printf 'Sparse image: %s\nVerification directory: %s\n' "$output" "$stage"
