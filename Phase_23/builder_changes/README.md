# Phase 23 - SeedSigner MicroPython Builder Changes (ESP32-P4 Slice A)

Patches and an applicator for the ESP32-P4 headless PSBT signing run.

## Overview

Slice A exercises the genuine SeedSigner signing stack (SeedQR decode -> Seed derivation -> PSBT ingestion -> PSBT parsing -> PSBT signing -> UR2 crypto-psbt encoding) without a display or camera.

The headless virtual framebuffer from Phase 18 owns UART RX, so the test cannot be driven by typing into the REPL. The P4 hook runs the signer from `stateless_main_src` before `Controller.start()`, emits the UR frames over UART, and returns control to the normal app startup.

The canonical runner and fixtures live in [`../fixtures/`](../fixtures/): `_headless_signer.py` and `_headless_fixtures.py`. The applicator stages those two files into the builder's `frozen_app/`; there are no per-target copies to drift.

## Components

1. **`patches/0001-manifest-headless-signer.patch`** — adds `_headless_fixtures.py` and `_headless_signer.py` to the P4 board manifest.
2. **`patches/0002-stateless-main-headless-signer.patch`** — replaces the old memory-probe block in `main.c` with an import of `_headless_signer`. The `try` only guards the import; exceptions from `run()` are not swallowed.
3. **`apply_changes.sh`** — `./apply_changes.sh [target_dir]` to apply, `./apply_changes.sh --revert [target_dir]` to revert. Default target: `~/Desktop/seedsigner-micropython-builder-upstream`.

## Verification

Build the payload, then run:

```sh
./Phase_23/tools/run_stateless_sign.sh p4
```

Expected signer output:

```text
[P23] === Phase 23-A Headless PSBT Signing Starting ===
...
[P23] QR 0 ur:crypto-psbt/...
[P23] SUCCESS: full stateless signing flow finished in ... ms
```

`verify_signed_psbt.py` then checks the frames against the committed test vector.
