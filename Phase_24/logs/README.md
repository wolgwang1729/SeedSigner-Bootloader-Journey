# Phase 24 — Adversarial matrix evidence

Each `.txt` file is the UART log of one `tools/emu/tamper_matrix.py` case,
captured on:

- `s3/` — esp-emu v1.1.0, ESP32-S3, SDSPI `cs=12`, 8 MB PSRAM.
- `p4/` — esp-emu v1.1.0, ESP32-P4 rev 1.3 route (rev0 ROM ELF + fresh virtual
  eFuse blob), SDMMC, 32 MB PSRAM.

`report.json` is the machine-readable pass/fail summary for that target. The
full matrix is 58/58 on both targets: malicious bundles halt with their expected
UART message and never log `Ready to boot payload`, `MicroPython ` or `>>> `;
the accepted-behaviour pins instead reach `Signature verification PASSED!`.
Post-verification `image-*`/`anti-phish-*` logs show the loader skipping the
TRNG fill because the harness pre-seeded the anti-phishing NVS state. See
`../Phase_24_Security_Campaign.md` for the case tables and the HN-1 fix.
