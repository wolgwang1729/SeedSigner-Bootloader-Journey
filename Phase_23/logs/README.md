# Phase 23 - Execution Logs

Committed evidence snapshots for the Phase 23 Slice A signing runs.

The original captures are historical: they were taken with the emulator/loader revision noted below. `Phase_23/tools/run_stateless_sign.sh` now drives the loader's current `--sd` path and writes reruns to `Phase_23/build/`, so reruns never overwrite this evidence. On December 11, 2026 the two emulator runs were reproduced with the loader CI's pinned esp-emu v1.1.0; those reruns are committed alongside the originals as the `*_v1.1.0.txt` files (the hardware log predates them and is unchanged).

## Log Files

| File | Target & Environment | Architecture | Execution Summary |
|---|---|---|---|
| `p4_emu_stateless_sign.txt` | ESP32-P4 (`esp-emu` v0.50.0, flash-overlay route) | RISC-V RV32IMAFCP | SB V2 -> secp256k1 multisig -> Cache MMU remap -> MicroPython app boot -> 3-input SegWit PSBT signed in 288 ms with 14.99 MB free PSRAM heap. Verified by `verify_signed_psbt.py`. |
| `p4_hw_stateless_sign.txt` | ESP32-P4 (physical DevKit v1.3) | RISC-V RV32IMAFCP | Silicon run: bundle uploaded to microSD over UART (`sd_upload.py`), SB V2 with virtual eFuses, multisig PASSED, anti-phishing `wonder echo bomb balcony`, 3-input PSBT signed in 631 ms, 14.99 MB free PSRAM heap. Consensus-verified. |
| `s3_emu_stateless_sign.txt` | ESP32-S3 (`esp-emu` v0.50.0) | Xtensa LX7 | Genuine SeedSigner signing stack on the S3 stateless bootloader: 3-input PSBT signed in 570 ms with 4.91 MB free MicroPython heap. Consensus-verified. |
| `p4_emu_stateless_sign_v1.1.0.txt` | ESP32-P4 (`esp-emu` v1.1.0, loader CI `--sd` path, Dec 11 2026 rerun) | RISC-V RV32IMAFCP | Same signed bundle over an emulated FAT32 SD card (SDMMC mount, TOCTOU-safe unmount, multisig): 3-input PSBT signed in 287 ms with 14,990,752 B free. |
| `s3_emu_stateless_sign_v1.1.0.txt` | ESP32-S3 (`esp-emu` v1.1.0, loader CI `--sd` path, Dec 11 2026 rerun) | Xtensa LX7 | Same bundle over emulated SD (SDSPI `cs=12`): 3-input PSBT signed in 569 ms with 4,912,608 B free. |

## Verification

All five logs verify on the host against the committed test vector:

```sh
python3 Phase_23/tools/verify_signed_psbt.py Phase_23/logs/p4_emu_stateless_sign.txt
python3 Phase_23/tools/verify_signed_psbt.py Phase_23/logs/p4_hw_stateless_sign.txt
python3 Phase_23/tools/verify_signed_psbt.py Phase_23/logs/s3_emu_stateless_sign.txt
python3 Phase_23/tools/verify_signed_psbt.py Phase_23/logs/p4_emu_stateless_sign_v1.1.0.txt
python3 Phase_23/tools/verify_signed_psbt.py Phase_23/logs/s3_emu_stateless_sign_v1.1.0.txt
```
