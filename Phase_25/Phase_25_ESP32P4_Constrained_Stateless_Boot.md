# Phase 25: Constrained Text Firmware Through the Stateless Loader (ESP32-P4)

- **Date:** December 14, 2026
- **Author:** Mayank (wolgwang)
- **Project:** SeedSigner Secure Boot, Bitshala Fellowship
- **Status:** **Complete on Dec 14, 2026**: esp-emu **and physical hardware** boot through the loader verified; hardware signed the test PSBT through the loader path (verifier PASS, SHA-256 `91621a6d…b6b941`, identical to the flash-route and emu results). Log: `logs/hw_loader_sign.txt`.
- **Hardware:** Waveshare ESP32-P4-WIFI6-DEV-KIT (v1.3, 16 MB flash, 32 MB PSRAM), **headless: no panel, no camera** (touch-LCD board/module still not procured). microSD in the on-board slot (LDO4 rail).
- **Repos:** payload `~/Desktop/seedsigner-constrained-ui-runner` (branch `feature/esp32p4-headless`); loader `~/Desktop/seedsigner-esp32-bootloader`. Emulator keyboard input: [`uart-tcp/`](./uart-tcp/).

---

The SeedSigner app booted through the stateless loader on a Waveshare ESP32-P4-WIFI6-DEV-KIT, loaded a SeedQR and unsigned PSBT from microSD, displayed the transaction for review over serial and saved `signed_tx.psbt` to the card. The host verified all three signatures. [PR #24 includes the demo and P4 board changes](https://github.com/aphrodoe/seedsigner-constrained-ui-runner/pull/24).

## Demo

[Watch the ESP32-P4 boot, review and sign a PSBT, and save it to microSD (WebM)](https://github.com/user-attachments/assets/e772143d-329f-4fb0-ae0e-38f960cafdeb)

## Why run the app?

[Phase 23](../Phase_23/Phase_23_SeedSigner_App_Boot.md) showed that the signing code worked after boot. Its startup script supplied the inputs and called the signer directly. That left a practical question: could someone use the app to select files, review a transaction, approve it and recover the signed file after the loader handed over the board?

Keith suggested trying `seedsigner-constrained-ui-runner`. Its text interface made it possible to exercise those steps on the devkit without waiting for the LCD and camera.

## The P4 app workflow

PR #24 adds the `SEEDSIGNER_P4_DEVKIT` board, a frozen `mpy_launcher.py` and a serial interface. The board has 16 MB of flash and 32 MB of PSRAM. The serial renderer draws a 25 × 16 character screen on UART0. Use **W/A/S/D** to move, **Enter** to select and **Q** to go back.

In `esp-emu`, use the [UART-over-TCP launcher](./uart-tcp/README.md). The emulator buffers standard input until Enter, while the menu needs each keystroke immediately.

1. Boot to the main menu. The app mounts the microSD card at `/sd` using `machine.SDCard` on SDMMC slot 0.
2. Select the unsigned PSBT and load the matching SeedQR from the card.
3. Review the recipient, change and fee. For the [three-input test transaction](https://testqrs.com/?tx=ss_native_segwit-change-3in), the amounts are 193,334 sats to the recipient, 96,666 sats in change and a 10,000 sat fee.
4. Approve signing. The app writes `/sd/signed_tx.psbt`. The hardware run read the file back over the MicroPython REPL for host verification.

The full workflow was tested in `esp-emu` 1.1.0 and on physical hardware. The devkit exposed an input bug that emulation missed: floating GPIO pins looked like button presses and sent the app back to the menu. [The serial input fix](https://github.com/aphrodoe/seedsigner-constrained-ui-runner/pull/24/commits/24b8dbde158d2946682c24f64fb0a3562695d2d9) stops polling GPIO buttons when the serial console owns input.

## Booting through the stateless loader

The PR covers the board, serial interface and SD support. The loader experiment also required a compatible memory layout and startup code. These were local integration changes to the same board. The standalone firmware from the PR cannot be used as a drop-in signed payload.

| Observation | What changed for the next run |
|---|---|
| The loader accepted the signature on the standalone image but rejected a segment at `0x400E0020`. | Link the mapped segments in the loader's PSRAM window starting at `0x48000000`. |
| The loader [jumped to the stock entry point](./logs/psramxip_no_shim_jump_hang.txt) and serial output stopped. | Use the stateless startup shim to preserve the loader's cache and memory mappings and install the app's interrupt vectors. |
| The shim reached app startup, then [the watchdog reset the emulator](./logs/emu_psramxip_shim_boot.txt). | Use single-core scheduling because the shim starts only CPU0. The [next emulator run](./logs/emu_psramxip_shim_boot2.txt) reached the main menu. |

On the physical rev 1.3 board, the preceding standalone flash installation had overwritten the loader's virtual-eFuse partition. Restoring that partition to its initial state let Secure Boot V2 initialize again. The loader then verified the signed SD bundle and started MicroPython. All eFuse operations were virtual.

## Checking the result

The [hardware session](./logs/hw_loader_sign.txt) records the review screens and the readback of `signed_tx.psbt`. The host verifier confirmed the original transaction ID, the 10,000 sat fee and all three input signatures. The signed file had the same SHA-256 digest (`91621a6d…b6b941`) as the standalone and emulator runs.

The serial interface exercised the app's review and approval screens. Camera scanning and QR display on a physical panel remain part of Phase 23 Slice B.
