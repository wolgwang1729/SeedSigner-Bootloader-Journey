# Phase 23 - SeedSigner MicroPython Builder Changes (ESP32-S3 Slice A)

Patches and an applicator for the ESP32-S3 headless PSBT signing run.

## Overview

This ports the Phase 23 Slice A signing pipeline to `WAVESHARE_ESP32_S3_TOUCH_LCD_35B`. It exercises the genuine SeedSigner signing stack (`embit`, UR/UR2, multi-input PSBT signing) on the S3 stateless bootloader.

The canonical runner and fixtures live in [`../fixtures/`](../fixtures/): `_headless_signer.py` and `_headless_fixtures.py`. The applicator stages those two files into the builder's `frozen_app/`; there are no per-target copies to drift.

## Components

1. **`files/manifest.py`** — freezes `seedsigner`, `embit`, `urtypes`, `_headless_fixtures.py`, and `_headless_signer.py`.
2. **`files/_boot.py`** — imports `_headless_signer` during early startup. The `try` only guards the import; an exception from `run()` is not swallowed.
3. **`patches/0001-s3-mpconfigboard-manifest.patch`** — sets `MICROPY_FROZEN_MANIFEST` for the S3 board.
4. **`patches/0002-s3-stateless-shim-extmem.patch`** — calls `heap_caps_malloc_extmem_enable(16384)` after registering the 5 MB PSRAM heap region, so MicroPython's allocator can expand into external memory.
5. **`apply_changes_s3.sh`** — `./apply_changes_s3.sh [target_dir]` to apply, `./apply_changes_s3.sh --revert [target_dir]` to revert. Default target: `~/Desktop/seedsigner-micropython-builder`.

## Verification

Build the payload, then run:

```sh
./Phase_23/tools/run_stateless_sign.sh s3
```

Expected tail:

```text
[P23] === Phase 23-A Headless PSBT Signing Starting ===
...
[P23] SUCCESS: full stateless signing flow finished in ... ms (free heap: ... B)
```

The committed logs are [`../logs/s3_emu_stateless_sign.txt`](../logs/s3_emu_stateless_sign.txt) (original capture) and [`../logs/s3_emu_stateless_sign_v1.1.0.txt`](../logs/s3_emu_stateless_sign_v1.1.0.txt) (Dec 11, 2026 rerun on the loader CI's pinned esp-emu v1.1.0); the verifier checks their UR frames against the test vector.
