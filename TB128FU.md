# Lenovo TB128FU (HX83102 panel variant)

This branch continues [ivoszbg/linux-next](https://github.com/ivoszbg/linux-next/tree/v6.14rc5-khaje), based on `v6.14rc5-khaje` (`36d4531832bf`). It targets the Snapdragon 680 / SM6225 TB128FU with a BOE HX83102P display and HX83102E SPI touchscreen.

The port includes panel initialization, Himax zero-flash firmware and algorithm-overlay loading, the HX83102E activation sequence, touch orientation, USB serial gadget integration in the released boot image, and the firmware configuration needed for Adreno 610 and WCN3990 Wi-Fi. It uses the `sm6225-lenovo-tb128-hx83102.dtb` device tree. Root is `/dev/sda18` (userdata).

## Download

See this fork's **Releases** for the boot image and SHA-256 checksum. Build your own root filesystem with your own accounts; no rootfs image is distributed here. The boot image contains a working Ubuntu dracut initramfs, modules and required firmware. It expects a compatible arm64 rootfs with the services described below.

The release records the tested image, rather than promising that arbitrary firmware, panel variants or userspace combinations work. Source history preserves the display/touch milestones as separate commits.

## Build the kernel

Use an arm64 Linux build environment, or an aarch64 cross compiler. Build dependencies include the usual Linux kernel tools (`make`, GCC/binutils, flex, bison, OpenSSL/ELF development headers), Python 3, and device-tree tools.

```sh
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- tb128fu_defconfig
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- -j"$(nproc)" \
    Image.gz qcom/sm6225-lenovo-tb128-hx83102.dtb modules
```

Keep these outputs together:

- `arch/arm64/boot/Image.gz`
- `arch/arm64/boot/dts/qcom/sm6225-lenovo-tb128-hx83102.dtb`
- Modules installed from the same build, with the same `make -s ARCH=arm64 kernelrelease` value.

The released boot uses `6.14.0-rc5-next-20250306-tb128fu+`. Rebuild the initramfs if your kernel release or module ABI differs; do not just rename a module directory.

## Prepare an Ubuntu rootfs

Use an arm64 Ubuntu rootfs (the development image used Ubuntu 26.04). For example, debootstrap can create the base on a host with working arm64 execution or QEMU binfmt support:

```sh
export ROOTFS=/absolute/path/to/rootfs
sudo debootstrap --arch=arm64 resolute "$ROOTFS" https://ports.ubuntu.com/ubuntu-ports/
```

Configure APT sources for both `main` and `universe`. Inside the rootfs, install a desktop appropriate for a touch device, Mesa/Freedreno, NetworkManager, `wpasupplicant`, `linux-firmware`, `rmtfs`, `tqftpserv`, `kmod`, and `sudo`. Ubuntu's `rmtfs` and `tqftpserv` packages pull in `libqrtr1`. For example, after mounting `/proc`, `/sys`, `/dev` and `/dev/pts` for normal chroot administration:

```sh
sudo chroot "$ROOTFS" apt-get update
sudo chroot "$ROOTFS" apt-get install ubuntu-desktop-minimal network-manager \
    wpasupplicant linux-firmware rmtfs tqftpserv kmod sudo mesa-utils
sudo chroot "$ROOTFS" adduser tablet
sudo chroot "$ROOTFS" usermod -aG sudo,video,render,input tablet
sudo make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- INSTALL_MOD_PATH="$ROOTFS" modules_install
```

Create `/etc/fstab` in that rootfs with:

```fstab
/dev/sda18 / ext4 defaults,noatime,errors=remount-ro 0 1
tmpfs /tmp tmpfs defaults,nosuid,nodev 0 0
tmpfs /run tmpfs defaults,nosuid,nodev 0 0
```

Set your own hostname, passwords, locale and login configuration. Ensure NetworkManager and the desktop session are enabled. Unmount any chroot bind mounts before building the filesystem image.

## Device firmware

Obtain the firmware from your own TB128FU factory package:

- `NON-HLOS.bin` contains `image/modem.mdt` and its `.bNN` segments, ADSP/CDSP segments, `wlanmdsp.mbn`, domain `.jsn` files, and `bdwlan*` board data.
- The factory vendor firmware directory contains `a630_sqe.fw`, `a610_zap.*`, and `Himax_firmware.bin`.
- The generic ath10k `WCN3990/hw1.0/firmware-5.bin[.zst]` comes from the rootfs's Linux firmware package.

Extract `NON-HLOS.bin` with 7-Zip. Some factory files omit the unused FAT volume tail. For the tested factory package only, the FAT header declares 209715200 bytes: pad a **copy** to that length before extraction if 7-Zip reports an unexpected end. Preserve all `image/*.mdt` and `image/*.bNN` filenames.

Prepare a new firmware overlay:

```sh
python3 tools/tb128fu/prepare-firmware.py \
    --stock /path/to/extracted/image \
    --vendor /path/to/vendor-firmware \
    --ath10k-firmware "$ROOTFS/usr/lib/firmware/ath10k/WCN3990/hw1.0/firmware-5.bin.zst" \
    --output /path/to/firmware-overlay
sudo tools/tb128fu/install-firmware.sh "$ROOTFS" /path/to/firmware-overlay
```

The preparation script rebuilds monolithic ELF images at their original program-header offsets and checks load-segment SHA-384 values against the original hash segment. It creates a device-specific ath10k board table from factory board IDs, preserving the data bytes. The script intentionally rejects unexpected layouts instead of silently producing a partial image.

Firmware paths used by this branch:

| Purpose | Path below `/lib/firmware` |
| --- | --- |
| Touch | `Himax_firmware.bin` |
| GPU SQE | `qcom/a630_sqe.fw` |
| GPU ZAP | `qcom/sm6225/LENOVO/TB128FU/a610_zap.mdt` and matching segments |
| Remote processors | `qcom/sm6225/LENOVO/TB128FU/{modem,adsp,cdsp}.mbn` |
| WLAN DSP / TFTP | `qcom/sm6225/LENOVO/TB128FU/wlanmdsp.mbn` |
| ath10k configuration | `ath10k/WCN3990/hw1.0/lenovo-tb128fu/{firmware-5.bin,board-2.bin}` |

`rmtfs` starts the modem with read-only partition backing (`-r -P -s`). `tqftpserv` serves firmware to its WLAN domain. The supplied configuration enables the needed modules and orders these services. The kernel provides the PD mapper and QRTR name service.

## Build a sparse userdata image

Install `mkfs.ext4`, `e2fsck`, `img2simg`, and `simg2img` on the host. With no bind mounts left under the rootfs:

```sh
ROOTFS_SIZE_GIB=12 tools/tb128fu/build-rootfs.sh "$ROOTFS" /path/to/ubuntu-tb128fu-sparse.img
```

The script preserves filesystem metadata, checks ext4, converts it to Android sparse format, and verifies a byte-for-byte round trip. The filesystem size is configurable; it does not automatically grow to occupy the whole userdata partition. Existing output files are not overwritten.

## Repack boot

Use a known-working boot image as the reference so its header parameters and initramfs are preserved. Install `mkbootimg`, `unpack_bootimg`, `cpio`, `gzip`, and `dtc` on the host.

```sh
python3 tools/tb128fu/build-boot.py \
    --reference /path/to/working-boot.img \
    --kernel arch/arm64/boot/Image.gz \
    --dtb arch/arm64/boot/dts/qcom/sm6225-lenovo-tb128-hx83102.dtb \
    --kernel-release "$(make -s ARCH=arm64 kernelrelease)" \
    --firmware-overlay /path/to/firmware-overlay \
    --output /path/to/boot-tb128fu.img
```

The working image uses header v2, 4096-byte pages, base 0, kernel offset `0x8000`, ramdisk offset `0x1000000`, DTB offset `0x1f00000`, and `root=/dev/sda18`. Firmware is appended as another gzip/newc initramfs archive, a format supported by the kernel. The script checks image payloads and the presence of matching modules; it does not replace modules inside the reference image.

## Diagnostics

After booting, collect:

```sh
sudo tb128fu-gpu-wifi-status
```

Look for a running modem remoteproc, ath10k's board ID and firmware result, a wireless interface, and a DRM render node. In the desktop session, `glxinfo -B` or `eglinfo -B` can confirm an Adreno/Freedreno renderer instead of software rendering.

The original integration gaps were compressed firmware unsupported by the kernel, missing modem/DSP firmware, missing host firmware services, and missing device-specific board data. A render node or a successful offline filesystem check alone is not evidence of functional GPU/Wi-Fi or a successful boot.
