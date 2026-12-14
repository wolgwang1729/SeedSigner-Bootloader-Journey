# Keyboard input over UART/TCP

`esp-emu` buffers standard input until Enter. This launcher connects your
terminal to the emulator's `--uart-tcp` port on localhost and forwards each
key immediately. Enter sends the carriage return MicroPython expects.

Run from the repository root in an interactive terminal:

```sh
python3 Phase_25/uart-tcp/run_interactive.py
```

Use **W/A/S/D** to move, **Enter** to select, **Q** to go back and **Ctrl-C**
to stop the emulator. Set `AUTO_START=0` to stay at the MicroPython REPL
instead of starting `mpy_launcher.main()`.

That launcher starts `esp-emu` with a copy of the card and virtual eFuses.
To run `esp-emu` directly, make fresh working copies first so signing does
not modify the source card image:

```sh
cp Phase_25/build/emu_sd.img Phase_25/build/interactive.img
cp Phase_25/build/emu_rev13.efuse Phase_25/build/interactive.efuse

esp-emu --chip esp32p4 \
  --firmware Phase_25/build/emu_loader_merged.bin \
  --psram-size 32M \
  --rom "$HOME/.espressif/tools/esp-rom-elfs/20241011/esp32p4_rev0_rom.elf" \
  --efuse Phase_25/build/interactive.efuse \
  --sd Phase_25/build/interactive.img \
  --uart-tcp 127.0.0.1:5555 \
  --timeout 3600s
```

Then, in a second terminal, attach the keyboard client:

```sh
python3 Phase_21/tools/repl_client.py --port 5555
```

At the REPL, start the app with `import mpy_launcher; mpy_launcher.main()`.

Or use the all-in-one launcher, which copies the card and eFuse files,
starts `esp-emu`, attaches your terminal and starts the app:

```sh
python3 Phase_25/uart-tcp/run_interactive.py
```

## On ESP32-P4 hardware instead

No `esp-emu`, `--sd` image or `--uart-tcp` bridge is needed. The board's
physical microSD card must contain the same three files as `emu_sd.img`:
`seedsigner_esp32p4.bin` (the signed payload the loader boots), `tx.psbt`
and `seed.txt`. Flash the loader and upload the bundle over UART — the
uploader runs from RAM, so the card does not need to be ejected:

```sh
source ~/esp/esp-idf-v5.5/export.sh
cd ~/Desktop/seedsigner-esp32-bootloader
./run.sh --target esp32p4 --port /dev/ttyACM0 flash
./run.sh --target esp32p4 --port /dev/ttyACM0 upload-sd seedsigner_esp32p4.bin --no-monitor
esptool.py --chip esp32p4 --port /dev/ttyACM0 --after hard_reset chip_id
```

If the board's flash most recently held a standalone firmware image, erase
the virtual-eFuse region first, otherwise stale bytes there make Secure
Boot V2 verification read garbage and boot-loop. This touches only that
flash area, never a physical eFuse:

```sh
esptool.py --chip esp32p4 --port /dev/ttyACM0 erase_region 0x28000 0x2000
```

The first boot then re-runs the anti-phishing TRNG flash fill, which
takes about two minutes on hardware. Open a serial terminal on UART0 at
115200 baud (for example `screen /dev/ttyACM0 115200`), wait for the
MicroPython REPL prompt, and start the app:

```python
import mpy_launcher; mpy_launcher.main()
```

Drive the menus with W/A/S/D, Enter and Q, exactly as in `esp-emu`. If a
lone keypress appears to sit until Enter, send the key followed by Enter
to make the selection. Signing writes `signed_tx.psbt` to the card root;
remove the card afterwards to read the file on the host. All eFuse
operations here are virtual — the loader's `run.sh` refuses to flash
otherwise.

## Inputs

Use Python 3 on Linux and `esp-emu` 1.1.0 or later on `PATH`. Supply the
following local files at their default paths or set the corresponding
environment variables:

| Variable | Default |
|---|---|
| `FIRMWARE` | `Phase_25/build/emu_loader_merged.bin` |
| `SD_SOURCE` | `Phase_25/build/emu_sd.img` (card with the signed app bundle and test files) |
| `EFUSE_SOURCE` | `Phase_25/build/emu_rev13.efuse` (virtual P4 rev 1.3 state) |
| `ROM` | `~/.espressif/tools/esp-rom-elfs/20241011/esp32p4_rev0_rom.elf` |

Each launch creates fresh working copies of the card and virtual eFuses
in `Phase_25/build/`. Retrieve `signed_tx.psbt` from `interactive.img`
before restarting. Emulator diagnostics go to `interactive_emu.log`.
