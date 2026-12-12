# Phase 23 - Test Fixtures

Committed test vector and the firmware overlay derived from it. The scenario is the official SeedSigner test suite entry [`ss_native_segwit-change-3in`](https://testqrs.com/?tx=ss_native_segwit-change-3in).

## Fixture Set

- **Scenario:** Native SegWit (P2WPKH), send with change, 3 inputs.
- **Identity:** Alice (24 words, master fingerprint `814d5ff8`).
- **Unsigned TXID:** `2a6f31c59e8d351a6d4a4002ce3b1b515d771add6610b21a1d7717f197311ad1`.
- **Inputs:** 3 Native SegWit inputs of 100,000 sats each (total 300,000 sats).
- **Outputs:**
  - Destination: `bc1qp75cd269r0m7rt0zgylmu83ge60d3zw3erg4vc` (193,334 sats).
  - Change: `bc1qrvzkqptcvh9trl4seumytkd42e4w0yfxya948s` (96,666 sats).
- **Fee:** 10,000 sats.

## Files

| File | Description |
|---|---|
| `psbt.txt` | Base64 unsigned PSBT (551 decoded bytes). |
| `seedqr.txt` | Standard numeric SeedQR for Alice (24 x 4 digits). |
| `expected.json` | Scenario metadata, txid, fee, and per-input sighash/pubkey ground truth. |
| `_headless_fixtures.py` | Generated firmware module containing the two payload strings. Do not edit by hand. |
| `_headless_signer.py` | Canonical runner shared by the P4 and S3 builder overlays. |

## Consistency Check

The fixture files are transcribed from the test vector, not synthesized. Validate them and confirm the frozen module is current with:

```sh
python3 Phase_23/tools/gen_fixture.py --check
```

To refresh `_headless_fixtures.py` after changing `psbt.txt` or `seedqr.txt`:

```sh
python3 Phase_23/tools/gen_fixture.py
```
