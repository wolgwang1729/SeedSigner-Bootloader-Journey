#!/usr/bin/env bash
# ==============================================================================
# run_stateless_sign.sh - Reproduce the Phase 23-A signing run in esp-emu.
#
# Usage:
#   ./Phase_23/tools/run_stateless_sign.sh p4
#   ./Phase_23/tools/run_stateless_sign.sh s3
#
# The script:
#   1. asks the loader's emulator CI to build the loader, sign the prebuilt
#      MicroPython payload, and put the bundle on an emulated FAT32 SD card;
#   2. boots that image in esp-emu with a real --sd card (current loader path);
#   3. runs verify_signed_psbt.py against the captured UART log.
#
# The committed Phase_23/logs/*.txt files are historical evidence snapshots.
# A rerun writes to Phase_23/build/ so it can never overwrite them.
#
# Env:
#   LOADER_ROOT   loader checkout (default ~/Desktop/seedsigner-esp32-bootloader)
#   PAYLOAD_BIN   prebuilt MicroPython app image (default per target)
#   SCRATCH       loader CI scratch dir (default /tmp/emu_ci)
#   TIMEOUT       esp-emu timeout (default 1800s; includes the anti-phish fill)
#   LOG_FILE      captured UART log (default Phase_23/build/<target>_emu_stateless_sign.txt)
#   P4_REV0_ROM   esp32p4 rev0 ROM ELF (P4 only)
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PHASE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
TARGET="${1:-}"

case "$TARGET" in
    s3|esp32s3)
        TARGET=s3
        CHIP=esp32s3
        PSRAM=8M
        SD_SPEC_EXTRA=",cs=12"
        BUILDER_ROOT="${BUILDER_ROOT:-$HOME/Desktop/seedsigner-micropython-builder}"
        PAYLOAD_BIN="${PAYLOAD_BIN:-$BUILDER_ROOT/build/WAVESHARE_ESP32_S3_TOUCH_LCD_35B/micropython.bin}"
        ;;
    p4|esp32p4)
        TARGET=p4
        CHIP=esp32p4
        PSRAM=32M
        SD_SPEC_EXTRA=
        BUILDER_ROOT="${BUILDER_ROOT:-$HOME/Desktop/seedsigner-micropython-builder-upstream}"
        PAYLOAD_BIN="${PAYLOAD_BIN:-$BUILDER_ROOT/build/WAVESHARE_ESP32_P4_WIFI6_TOUCH_LCD_43-PRE_REV3_STATELESS/micropython.bin}"
        ;;
    *)
        echo "usage: $0 {s3|p4}" >&2
        exit 2
        ;;
esac

LOADER_ROOT="${LOADER_ROOT:-$HOME/Desktop/seedsigner-esp32-bootloader}"
SCRATCH="${SCRATCH:-/tmp/emu_ci}"
TIMEOUT="${TIMEOUT:-1800s}"
LOG_DIR="$PHASE_DIR/build"
LOG_FILE="${LOG_FILE:-$LOG_DIR/${TARGET}_emu_stateless_sign.txt}"
CI="$LOADER_ROOT/tools/emu/run_emu_ci.sh"
EMU_BIN="$SCRATCH/emu_$TARGET.bin"
CARD="$SCRATCH/card_$TARGET.img"

command -v esp-emu >/dev/null 2>&1 || {
    echo "ERROR: esp-emu not found on PATH (need >= 1.1.0 for --sd)" >&2
    exit 1
}
[ -x "$CI" ] || {
    echo "ERROR: loader emulator CI not found: $CI" >&2
    exit 1
}
[ -f "$PAYLOAD_BIN" ] || {
    echo "ERROR: payload not found: $PAYLOAD_BIN" >&2
    echo "Build it first (see Phase_23/Phase_23_SeedSigner_App_Boot.md)." >&2
    exit 1
}
[ -f "$BUILDER_ROOT/frozen_app/_headless_signer.py" ] || {
    echo "WARNING: $BUILDER_ROOT/frozen_app/_headless_signer.py is missing." >&2
    echo "         Apply the Phase 23 overlay before building the payload:" >&2
    if [ "$TARGET" = s3 ]; then
        echo "         Phase_23/builder_changes_s3/apply_changes_s3.sh" >&2
    else
        echo "         Phase_23/builder_changes/apply_changes.sh" >&2
    fi
}

mkdir -p "$LOG_DIR"

echo "=== Phase 23 Slice A: stateless signing on $TARGET ==="
echo "Loader:  $LOADER_ROOT"
echo "Payload: $PAYLOAD_BIN"
echo "Log:     $LOG_FILE"

echo "--> 1. Building loader + signing payload + preparing SD card..."
PAYLOAD_BIN="$PAYLOAD_BIN" SCRATCH="$SCRATCH" "$CI" build "$TARGET"

for artifact in "$EMU_BIN" "$CARD"; do
    if [ ! -f "$artifact" ]; then
        echo "ERROR: expected build artifact missing: $artifact" >&2
        exit 1
    fi
done

ARGS=(--chip "$CHIP" --firmware "$EMU_BIN" --psram-size "$PSRAM"
      --timeout "$TIMEOUT" --exit-on "[P23] SUCCESS"
      --sd "$CARD$SD_SPEC_EXTRA")

if [ "$TARGET" = p4 ]; then
    ROM_ELF="${P4_REV0_ROM:-$HOME/.espressif/tools/esp-rom-elfs/20241011/esp32p4_rev0_rom.elf}"
    if [ ! -f "$ROM_ELF" ]; then
        ROM_ELF="$(find "$HOME/.espressif/tools/esp-rom-elfs" \
            -name esp32p4_rev0_rom.elf 2>/dev/null | head -n1 || true)"
    fi
    if [ -z "$ROM_ELF" ] || [ ! -f "$ROM_ELF" ]; then
        echo "ERROR: esp32p4 rev0 ROM ELF not found (set P4_REV0_ROM)" >&2
        exit 1
    fi
    EFUSE_BLOB="$SCRATCH/efuse_p4_rev1.3.bin"
    [ -f "$EFUSE_BLOB" ] || {
        echo "ERROR: virtual eFuse blob missing: $EFUSE_BLOB" >&2
        exit 1
    }
    ARGS+=(--rom "$ROM_ELF" --efuse "$EFUSE_BLOB")
fi

echo "--> 2. Booting $EMU_BIN with the emulated SD card..."
set +e
esp-emu "${ARGS[@]}" 2>&1 | tee "$LOG_FILE"
EMU_RC=${PIPESTATUS[0]}
set -e
echo "esp-emu exit code: $EMU_RC"

echo "--> 3. Verifying signed PSBT with host verification script..."
python3 "$SCRIPT_DIR/verify_signed_psbt.py" "$LOG_FILE"

echo "=== Phase 23 Slice A ($TARGET): VERIFIED SUCCESSFUL ==="
