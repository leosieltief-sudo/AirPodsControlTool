#!/bin/sh
# Builds the AirPods Control WSL2 kernel: the stock Microsoft WSL kernel (same tag, same config) plus
#   * MediaTek USB Bluetooth support (CONFIG_BT_HCIBTUSB_MTK) and the Bluetooth stack as modules,
#   * USB IDs that the 6.6 btusb table is missing (kernel/patches/*.patch),
#   * the firmware loader's sysfs fallback (CONFIG_FW_LOADER_USER_HELPER).
# NO firmware is built into the image. The WSL kernel cannot read /lib/firmware of a distribution (the loader looks in
# the VM's root namespace), so the bridge feeds the MediaTek firmware through /sys/class/firmware at attach time
# (bridge/linux/fwload.py, files from the distribution's own linux-firmware-mediatek package). This keeps the
# firmware out of the kernel binary, as its licence requires (kernel/LICENCE.mediatek), and lets releases ship the kernel.
# Output (in $OUT): bzImage, modules.vhdx, config, SHA256SUMS, BUILDINFO.
# Usage (inside an Alpine WSL distro, as root):  sh build-kernel.sh <out-dir> [tag]
#   SRC_OUT=<dir>  also writes the exact kernel source (tag + patches applied) as <tag>-airpodscontrol-src.tar.gz
#                  (GPL-2.0 corresponding source, attached to the GitHub release next to the installer)
set -eu

OUT=${1:?output directory}
TAG=${2:-linux-msft-wsl-6.6.114.1}
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=/build/linux
JOBS=$(nproc)

log() { echo "== $(date +%H:%M:%S) $*"; }

apk add --no-cache build-base bc bison flex openssl-dev elfutils-dev perl python3 git linux-headers \
    ncurses-dev pahole zstd xz diffutils findutils tar coreutils e2fsprogs qemu-img util-linux kmod bash >/dev/null

if [ ! -d "$SRC/.git" ]; then
    log "clone $TAG"
    mkdir -p /build
    git clone --depth 1 -b "$TAG" https://github.com/microsoft/WSL2-Linux-Kernel.git "$SRC"
fi
cd "$SRC"
# revert sources to the tag (build outputs are kept, so a re-run is incremental)
git checkout -q -- .
COMMIT=$(git rev-parse HEAD)

log "patches"
for p in "$HERE"/patches/*.patch; do git apply --verbose "$p"; done

log "config"
cp Microsoft/config-wsl .config
# Stock config-wsl builds USB, usbip and Bluetooth as modules (CONFIG_USB=m), so btusb/btmtk stay modules too
# (shipped in modules.vhdx). Only the MediaTek part and the firmware sysfs fallback are switched on.
./scripts/config --file .config \
    --set-str LOCALVERSION "-microsoft-standard-WSL2-btmtk" \
    --module BT --enable BT_BREDR --enable BT_LE --module BT_RFCOMM \
    --module BT_HCIBTUSB --enable BT_HCIBTUSB_MTK --module BT_MTK \
    --enable FW_LOADER --enable FW_LOADER_USER_HELPER --disable FW_LOADER_USER_HELPER_FALLBACK \
    --set-str EXTRA_FIRMWARE ""
make olddefconfig >/dev/null
for s in BT BT_BREDR BT_LE BT_RFCOMM BT_HCIBTUSB BT_HCIBTUSB_MTK BT_MTK; do
    v=$(grep -E "^CONFIG_$s=[ym]" .config || true)
    [ -n "$v" ] || { echo "config check failed for $s" >&2; exit 1; }
done
grep -q '^CONFIG_BT_HCIBTUSB_MTK=y' .config || { echo "BT_HCIBTUSB_MTK not enabled" >&2; exit 1; }
grep -q '^CONFIG_FW_LOADER_USER_HELPER=y' .config || { echo "FW_LOADER_USER_HELPER not enabled" >&2; exit 1; }
grep -q '^CONFIG_SYSCTL=y' .config || { echo "SYSCTL not enabled (needed for firmware_config/force_sysfs_fallback)" >&2; exit 1; }
if grep -qE '^CONFIG_EXTRA_FIRMWARE="[^"]' .config; then echo "firmware must not be built into the image" >&2; exit 1; fi

log "build ($JOBS jobs)"
make -j"$JOBS" >/build/make.log 2>&1 || { tail -40 /build/make.log; exit 1; }
RELEASE=$(make -s kernelrelease)

log "modules ($RELEASE)"
rm -rf /build/modules
# stripped: with debug info the modules are ~2 GB, stripped they are about the size of Microsoft's modules.vhd
make INSTALL_MOD_PATH=/build/modules INSTALL_MOD_STRIP=1 modules_install >/build/modules.log 2>&1
rm -f /build/modules.vhdx
# the Microsoft script reads $SUDO_USER under 'set -u'; define it when not running via sudo
SUDO_USER="${SUDO_USER:-}" bash Microsoft/scripts/gen_modules_vhdx.sh /build/modules "$RELEASE" /build/modules.vhdx >/build/vhdx.log 2>&1 \
    || { tail -5 /build/vhdx.log; exit 1; }

log "output"
mkdir -p "$OUT"
cp arch/x86/boot/bzImage "$OUT/bzImage"
cp /build/modules.vhdx "$OUT/modules.vhdx"
cp .config "$OUT/config"
cat > "$OUT/BUILDINFO" <<EOF
release=$RELEASE
source=https://github.com/microsoft/WSL2-Linux-Kernel
tag=$TAG
commit=$COMMIT
patches=$(cd "$HERE/patches" && ls *.patch | tr '\n' ' ')
firmware=none built in; MediaTek firmware is loaded at run time from the distribution's linux-firmware-mediatek package (bridge/linux/fwload.py)
built=$(date -u +%Y-%m-%dT%H:%M:%SZ)
EOF
( cd "$OUT" && sha256sum bzImage modules.vhdx config > SHA256SUMS )
cat "$OUT/BUILDINFO"
if [ -n "${SRC_OUT:-}" ]; then
    log "source archive"
    mkdir -p "$SRC_OUT"
    # tracked files of the tag with the patches applied (git stash create records the working tree without touching it)
    TREE=$(git stash create || true)
    git archive --format=tar.gz --prefix="$TAG-airpodscontrol/" -o "$SRC_OUT/$TAG-airpodscontrol-src.tar.gz" "${TREE:-HEAD}"
    cp .config "$SRC_OUT/config"
fi
log "done"
