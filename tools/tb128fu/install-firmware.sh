#!/bin/bash
# Install a generated firmware overlay and service configuration into an offline rootfs.
set -euo pipefail
if [[ $EUID != 0 || $# != 2 ]]; then
    echo "Usage: sudo $0 ROOTFS FIRMWARE_OVERLAY" >&2
    exit 1
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
target=$(realpath -- "$1")
overlay=$(realpath -- "$2")
test -f "$target/etc/os-release"
test -f "$overlay/usr/lib/firmware/qcom/sm6225/LENOVO/TB128FU/modem.mbn"
test -x "$target/usr/bin/rmtfs"
test -x "$target/usr/bin/tqftpserv"
# Keep generated system files owned by root, regardless of the build user's UID.
cp -a -- "$overlay/usr/." "$target/usr/"
while IFS= read -r -d '' rel; do
    chown -h 0:0 -- "$target/${rel#./}"
done < <(cd "$overlay" && find usr -print0)
install -Dm644 "$here/services/tb128fu-wireless.conf" "$target/etc/modules-load.d/tb128fu-wireless.conf"
for name in rmtfs tqftpserv; do
    install -Dm644 "$here/services/$name.service.d/tb128fu.conf" \
        "$target/etc/systemd/system/$name.service.d/tb128fu.conf"
done
install -Dm755 "$here/tb128fu-gpu-wifi-status" "$target/usr/local/sbin/tb128fu-gpu-wifi-status"
systemctl --root="$target" enable rmtfs.service tqftpserv.service
