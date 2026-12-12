# Phase 24: Security Campaign — Adversarial Bundle Matrix (Hardware-Free)

- **Date:** December 5, 2026 (matrix expanded December 12, 2026)
- **Author:** Mayank (wolgwang)
- **Project:** SeedSigner Secure Boot — Bitshala Fellowship
- **Status:** **Complete** - hardware-free adversarial SD-bundle matrix closed December 12, 2026: 58/58 fail-closed cases on emulated ESP32-S3 and ESP32-P4 rev 1.3, one memory-safety finding fixed (HN-1).
- **Hardware:** **None.** esp-emu v1.1.0 on ESP32-S3 and ESP32-P4 rev 1.3 (rev0 ROM + virtual-eFuse blob). Zero physical eFuse burns, zero board interaction.
- **Scope Notice:** Emulator-evidence only. This campaign proves fail-closed behaviour of the loader against attacker-controlled SD bundles; it adds no physical-silicon or fault-injection claim.

---

## 1. Why now

The roadmap's Phase 24 budget note (Oct 19, 2026) already says emu attack replay needs no hardware. Two gaps made it the right next move:

1. **Only the happy path was automated.** The `emulator-repl` CI job boots a correctly signed bundle through the real SD path and checks a live MicroPython REPL. Nothing in CI proved that a malformed, downgraded or tampered bundle is *rejected*.
2. **The parser tests and the trust tests live on different layers.** Phase 19 and the host suite cover parser arithmetic (`esp_image.c`, `bundle_validate.c`). Phase 14 covered physical attacks on silicon. The loader's trust decisions — storage limits, header validation, platform binding, downgrade policy, multisig verification — had no automated adversarial replay through the path an attacker actually controls.

Hardware being unavailable does not block this: esp-emu 1.1.0 models a FAT32 SD card (`--sd`), so the unmodified loader mounts, reads, unmounts and verifies exactly as on the board.

---

## 2. Claim under test

> An attacker who fully controls the bytes on the SD card cannot reach the payload hand-off without a bundle that is correctly signed, targeted at this platform, and at an acceptable version.

The matrix exercises every fail-closed branch before `do_mmu_mapping_and_jump_*()`:

- storage limits (missing/empty/oversized/undersized files, raw images, an
  unformatted card, a directory at the target path, a hostile second file),
- section-header integrity (magic, struct revision, struct CRC, payload size
  bounds and the protocol maximum, version maximum, section-name rules),
- the attribute sub-parser (overrun, garbage after the terminator, platform
  attribute missing / embedded NUL / too long),
- platform binding, downgrade policy and the current no-anti-rollback behaviour,
- payload and signature tampering, including a signature section transplanted
  from another valid bundle and a perfect bundle signed by a non-vendor key,
- the post-verification ESP image parser (magic, segment count/length/bounds,
  load-address windows and the S3 JMP zone), and
- the post-verification anti-phishing digest check.

A case passes only if the expected UART rejection appears **and** the log contains no `Ready to boot payload`, no MicroPython banner and no REPL prompt. A small set of **accepted-behaviour pins** passes on purpose (trailing bytes/bundles ignored, signature `struct_rev` ignored, `pl_crc` not read, v1 after v2 still accepted) so future hardening changes them explicitly.

---

## 3. Harness

`seedsigner-esp32-bootloader/tools/emu/tamper_matrix.py`:

- takes the merged flash image and a valid signed bundle produced by `tools/emu/run_emu_ci.sh build <target>`;
- crafts the card contents per case on a fresh 64 MiB FAT32 card image (`mkfs.vfat` + `mcopy`/`mmd`), using the loader's exact `/sdcard/<platform>.bin` path — a plain file, no file, a wrong filename, a directory, an unformatted volume, or a file plus a hostile extra;
- boots the **unmodified** loader with `esp-emu --sd` and a fresh virtual-eFuse blob per P4 case (clean Secure Boot V2 first-burn every time);
- uses `--exit-on` with the expected UART marker so failures finish in seconds rather than waiting for the emulator timeout (window/alloc messages differ per target, so a case may pin one marker per target);
- re-signs the `policy-*` and `image-*` cases with the test key, so rejection is proven on a **cryptographically valid** bundle, not merely on a corrupted one;
- for post-verification cases, seeds the anti-phishing NVS state (`APOK` magic + SHA-256 of `random_fill`) over the bytes already in the merged flash image, so the loader skips its multi-megabyte TRNG fill while the real verification branch still runs;
- supports multi-boot sequences on one persisted flash image (`--save-state`) for policy pins;
- validates its own case table (`--self-test`, also run implicitly) so duplicate names or invalid field values fail before any emulator boot;
- writes per-case UART logs plus `report.json`, and exits non-zero if any case misbehaves.

The baseline `control-valid` case proves the harness can observe a successful Layer 2 verification on the same image.

---

## 4. Matrix (58 cases)

### Baseline and storage (12)

| Case | Crafted input | Branch exercised | Expected UART |
|---|---|---|---|
| `control-valid` | baseline signed bundle | signature/platform/version pass | `Signature verification PASSED!` |
| `storage-missing` | card without the bundle | `stat()` (`storage_*.c`) | `not found. Halting.` |
| `storage-empty` | 0-byte file | `st_size == 0` | `Invalid firmware size: 0` |
| `storage-oversize` | 8 MiB + 1 byte | `st_size > MAX_FIRMWARE_SIZE` | `Invalid firmware size` |
| `storage-1byte` | 1 zero byte | `bundle_validate_min_size()` | `Bundle too small` |
| `storage-tiny` | 16 zero bytes | `bundle_validate_min_size()` | `Bundle too small` |
| `storage-raw-image` | raw ESP image | no `SECT` magic | `raw images are not accepted` |
| `storage-unformatted` | card without a FAT superblock | `esp_vfs_fat_sdmmc_mount()` | `Failed to mount SD card` |
| `storage-dir` | directory at the target path | `stat()` reports size 0 | `Invalid firmware size: 0` |
| `storage-wrong-name` | bundle under another filename | `stat()` fails | `not found. Halting.` |
| `storage-max-exact` | exactly 8 MiB | size guard passes, next check rejects | `PSRAM alloc failed` (S3) / `No Specter section header` (P4) |
| `storage-second-file` | valid bundle + hostile `evil.bin` | loader opens only the platform name | `Signature verification PASSED!` |

### Main header and section name (12)

| Case | Crafted input | Branch exercised | Expected UART |
|---|---|---|---|
| `hdr-magic` | main magic flipped | `magic != BL_SECT_MAGIC` | `No Specter section header` |
| `hdr-struct-crc` | struct CRC flipped | `blsect_validate_header()` | `Invalid Specter section header` |
| `hdr-struct-rev` | `struct_rev = 2` | `blsect_validate_header()` | `Invalid Specter section header` |
| `hdr-zero-size` | `pl_size = 0` | `blsect_validate_header()` | `Invalid Specter section header` |
| `hdr-proto-max-size` | `pl_size = 16 MiB + 1` | `BL_PAYLOAD_SIZE_MAX` | `Invalid Specter section header` |
| `hdr-ver-above-max` | `pl_ver = 0xFFFFFFFF` | `BL_VERSION_MAX` | `Invalid Specter section header` |
| `hdr-oob-size` | `pl_size = file size` | `bundle_validate_main_size()` | `Payload size out of bounds` |
| `hdr-truncated-main` | file cut inside payload | `bundle_validate_main_size()` | `Payload size out of bounds` |
| `hdr-name-digits` | name `1ain` | first byte must be a letter | `Invalid Specter section header` |
| `hdr-name-embedded-nul` | name `ma\0n` | non-zero bytes after the NUL | `Invalid Specter section header` |
| `hdr-name-not-terminated` | 16-letter name, no NUL | name must be terminated | `Invalid Specter section header` |
| `hdr-name-sign` | main renamed `sign` | `blsect_is_payload()` false | `Hash calculation failed` |

### Attribute sub-parser (5)

| Case | Crafted input | Branch exercised | Expected UART |
|---|---|---|---|
| `attr-overrun` | size byte runs past the list | `validate_attributes()` | `Invalid Specter section header` |
| `attr-garbage-after-null` | `0xAA` after the terminator | `validate_attributes()` | `Invalid Specter section header` |
| `attr-platform-missing` | no platform attribute | `blsect_get_attr_str()` fails | `Invalid platform attribute` |
| `attr-platform-embedded-nul` | platform value contains `\0` | `blsect_get_attr_str()` fails | `Invalid platform attribute` |
| `attr-platform-too-long` | 33-byte platform value | exceeds `BL_ATTR_STR_MAX` | `Invalid platform attribute` |

### Policy and crypto (13)

| Case | Crafted input | Branch exercised | Expected UART |
|---|---|---|---|
| `policy-platform` | correctly signed other-target bundle | `strcmp(platform, EXPECTED_PLATFORM)` | `Invalid platform attribute` |
| `policy-downgrade` | correctly signed `pl_ver = 0` | `main_hdr->pl_ver < 1` | `Firmware downgrade detected` |
| `crypto-payload-flip` | one payload byte flipped | SHA-256 + secp256k1 multisig | `Signature verification failed` |
| `crypto-sig-flip` | one signature byte flipped | secp256k1 multisig | `Signature verification failed` |
| `struct-sig-missing` | bundle ends after main payload | `bundle_validate_sig_section()` | `Signature section out of bounds` |
| `struct-sig-magic` | signature magic corrupted | `blsect_is_signature()` | `Signature section missing or invalid` |
| `struct-sig-truncated` | signature header cut in half | `bundle_validate_sig_section()` | `Signature section out of bounds` |
| `struct-sig-size` | signature `pl_size` past EOF | `bundle_validate_sig_section()` | `Signature section out of bounds` |
| `struct-sig-empty` | signature `pl_size = 0` | multisig parser gets no bytes | `Signature verification failed` |
| `struct-sig-name-boot` | valid magic, name `boot` | `blsect_is_signature()` | `Signature section missing or invalid` |
| `struct-sig-len-64` | signature truncated to 64 bytes | multisig parser | `Signature verification failed` |
| `struct-sig-transplant` | signature from another valid bundle | hash covers original header/payload | `Signature verification failed` |
| `struct-sig-wrong-key` | perfect bundle, non-vendor key | `blsig_verify_multisig()` vs `vendor_keys[]` | `valid signature(s), need 1` |

### ESP image parser, post-verification (9)

These payloads are mutated and then re-signed with the test key, so the loader
genuinely reaches `esp_image_plan()`.

| Case | Crafted input | Branch exercised | Expected UART |
|---|---|---|---|
| `image-bad-magic` | image magic `0x00` | `hdr.magic != 0xE9` | `Bad image magic` |
| `image-zero-segments` | `segment_count = 0` | header validation | `Bad segment count` |
| `image-many-segments` | `segment_count = 17` | `MAX_SEGMENT_COUNT` | `Bad segment count` |
| `image-seg-bad-length` | segment `data_len = 9 MiB` | `data_len > MAX_FIRMWARE_SIZE` | `bad length` |
| `image-seg-data-oob` | segment `data_len = 8 MiB - 1` | data extent past the bundle | `data out of bounds` |
| `image-seg-bad-window` | segment load `0x40000000` | target memory windows | `outside recognized S3/P4 memory windows` |
| `image-seg-jmp-zone` | segment load `0x403A0000` | S3 JMP-zone overlap (out-of-window on P4) | `starts inside loader's JMP zone` / P4 window message |
| `image-seg-jmp-collide` | starts below, ends inside `0x403A0000` | S3 JMP-zone overlap | `collides with loader's JMP zone` / P4 window message |
| `image-parse-into-sig` | one-segment header-only image | parser reads the signature section as the segment header | `outside recognized S3/P4 memory windows` |

### Anti-phishing and accepted-behaviour pins (7)

| Case | Crafted input | Branch exercised | Expected UART |
|---|---|---|---|
| `anti-phish-flash-tamper` | correct digest, one `random_fill` byte changed | `verify_anti_phishing_proof()` memcmp | `FLASH TAMPERED` |
| `anti-phish-wrong-hash` | digest matching nothing | `verify_anti_phishing_proof()` memcmp | `Anti-phishing verification failed` |
| `struct-trailing-garbage` | 1 KiB after the signature section | ignored (pin) | `Signature verification PASSED!` |
| `struct-trailing-bundle` | a second bundle appended | ignored (pin) | `Signature verification PASSED!` |
| `struct-sig-rev-ignored` | signature `struct_rev = 99` | not validated (pin) | `Signature verification PASSED!` |
| `hdr-pl-crc-wrong` | `pl_crc` flipped | not read; signature covers the header | `Signature verification failed` |
| `policy-rollback-accepted` | v2 boots, then v1 on same flash | anti-rollback not implemented (pin) | `Signature verification PASSED!` (both boots) |

---

## 5. Results

| Target | Emulation route | Result | Host tests |
|---|---|---|---|
| **ESP32-S3** | esp32s3 machine, SDSPI `cs=12`, 8 MB PSRAM | **58/58 PASS** | 13,734 assertions / 38 cases |
| **ESP32-P4** | rev 1.3 route: rev0 ROM ELF + virtual eFuse, SDMMC, 32 MB PSRAM | **58/58 PASS** | 13,731 assertions / 37 cases |

Logs: `Phase_24/logs/s3/` and `Phase_24/logs/p4/` (one UART log per case + `report.json`).

Representative UART:

```text
# storage-1byte
I (193) SEEDSIGNER_LOADER: Loaded 1 bytes from /sdcard/seedsigner_esp32s3.bin
E (193) SEEDSIGNER_LOADER: Bundle too small (1 bytes, need at least 256). Halting.

# crypto-payload-flip
I (203) SEEDSIGNER_LOADER: Performing secp256k1 multisig verification...
E (243) SEEDSIGNER_LOADER: Signature verification failed: Signature verification failed

# policy-downgrade
I (203) SEEDSIGNER_LOADER: Firmware version: 0
E (203) SEEDSIGNER_LOADER: Firmware downgrade detected! Halting.

# image-seg-bad-window (validly signed, post-verification)
E (5003) SEEDSIGNER_LOADER: Segment 0 load addr 0x40000000 outside recognized S3 memory windows. Halting.

# anti-phish-flash-tamper (NVS digest pre-seeded, one random_fill byte changed)
E (5003) anti_phish: FLASH TAMPERED! Hash mismatch detected.
```

No malicious case logged `Ready to boot payload`, `MicroPython ` or `>>> `; the
accepted-behaviour pins that expect success stopped at
`Signature verification PASSED!`.

---

## 6. Finding: sub-header bundle read (fixed)

**HN-1 (hardening, severity low):** `load_firmware_from_sd()` rejects `st_size == 0` and `st_size > 8 MiB`, but accepts a 1-3 byte file. `main.c` then dereferenced `main_hdr->magic` before any size check. `heap_caps_aligned_alloc(65536, 1, ...)` only guarantees one usable byte, so this was an out-of-bounds read (and a 1-in-2³² chance of a false magic match continuing into a 256-byte header read). It is fail-closed in practice, but it is undefined behaviour and exactly the kind of gap a fuzzer would flag.

Fix (bootloader `8828674`): `bundle_validate_min_size()` rejects `fw_size < sizeof(bl_section_t)` before the dereference, with `Bundle too small` on UART. Host regression added to `host_test/tests/test_bundle_bounds.cpp`; the emulator matrix now covers 1-byte and 16-byte files (`b124b04`).

No other loader defect was found: all previously designed rejection paths fired with the intended message and none leaked into the hand-off.

---

## 7. Boundary

- This is **emulator evidence**, not a silicon claim. Physical fault injection, power glitching, flash tampering and the cold-boot campaign need hardware and are tracked separately from this emulator campaign.
- The matrix now covers the **post-verification ESP image parser** and the **anti-phishing digest check** in emu as well: post-verification cases are signed (so they reach the parser) and boot with the anti-phishing NVS state pre-seeded, so the loader skips the TRNG fill while still running the real branch. The host parser suite (`test_esp_image.cpp`, `test_bundle_bounds.cpp`) still feeds `esp_image_plan()` directly for cheap, sanitizer-friendly malformed-buffer coverage; a few arithmetic guards (MMU/copy-table overflow under the 16-segment cap, `uint64` end-overflow inside a target window) are unreachable from any shape-valid image and remain covered by inspection.
- Physical anti-phishing flash tampering (erase/write across resets) is Phase 13/14/20 silicon work; the emulator cases cover a digest mismatch and a byte flip behind a correct digest.
- Hand-off tasks outside this campaign's acceptance (reproducible builds + BOM, ESP-IDF v6+ audit, repository transfer) are tracked in `Roadmap.MD`.

---

## 8. Reproduce

```bash
cd seedsigner-esp32-bootloader
. ~/esp/esp-idf-v5.5/export.sh

# Build loader + baseline bundle + merged image (dummy payload is enough:
# every rejection happens before the payload runs).
PAYLOAD_BIN=/tmp/dummy_payload.bin \
  SCRATCH=/tmp/emu_tamper tools/emu/run_emu_ci.sh build s3

python3 tools/emu/tamper_matrix.py --target s3 \
  --flash /tmp/emu_tamper/emu_s3.bin \
  --bundle /tmp/emu_tamper/bundle_s3.bin \
  --repo /tmp/emu_tamper --out /tmp/emu_tamper/tamper

# P4
PAYLOAD_BIN=/tmp/dummy_payload.bin \
  SCRATCH=/tmp/emu_tamper_p4 tools/emu/run_emu_ci.sh build p4
python3 tools/emu/tamper_matrix.py --target p4 \
  --flash /tmp/emu_tamper_p4/emu_p4.bin \
  --bundle /tmp/emu_tamper_p4/bundle_p4.bin \
  --repo /tmp/emu_tamper_p4 --out /tmp/emu_tamper_p4/tamper \
  --p4-rom ~/.espressif/tools/esp-rom-elfs/20241011/esp32p4_rev0_rom.elf
```

CI runs the same matrix for both targets after the REPL gate in
`.github/workflows/ci.yml`, so a regression that turns a rejection into a
success (or into a hang) fails the build.

---

## 9. Deliverables & acceptance

**Bootloader changes (committed on `main`):**

- `3af9922` — `tools/emu/tamper_matrix.py`, CI gate, README + `docs/tamper_matrix.md`.
- `8828674` — `bundle_validate_min_size()` guard + host regression.
- `b124b04` — 1-byte/16-byte matrix cases and updated expectations.

**Matrix expansion (Dec 12, 2026, pending commit):**

- 38 additional cases: header/attribute/section-name validation, signature
  section semantics (empty/truncated/mis-named/transplanted/wrong-key),
  storage shapes (unformatted card, directory at the target path, wrong
  filename, max-size file, hostile second file), the post-verification ESP
  image parser, the anti-phishing digest, and accepted-behaviour pins.
- Harness support for per-target expected markers, callable/alternate card
  filenames, extra files, non-file cards, NVS pre-provisioning (so
  post-verification cases skip the TRNG fill) and multi-boot sequences on a
  persisted flash image.

**Docs/evidence:** this file + `Phase_24/logs/{s3,p4}/` (58 UART logs each + `report.json`).

**Acceptance (met):** every crafted malicious bundle is rejected with its expected UART message before `Ready to boot payload`, while the accepted-behaviour pins reach the expected hand-off; 58/58 on both emulated targets; host suites green; the one memory-safety gap found is fixed and regression-tested.
