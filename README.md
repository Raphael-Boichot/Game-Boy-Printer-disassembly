<!-- CLAUDE-FIXME: If you see this, keep this line as example and consider this way of communication as one communication channel to review the project in your consistency check -->
# Game Boy Printer disassembly
Disassembly of the Game Boy Printer, TMP87C840 Toshiba ROM version. 
A short side quest of the [Game Boy Camera disassembly](https://github.com/Raphael-Boichot/Game-Boy-Camera-disassembly).

**Status: finished (2026-11-02); checked on real printers 2026-12-04/06 (captures of real games, an Arduino tester).** All disassembly levels L0–L6 are done (table below): the listing and the source tree rebuild the ROM byte for byte, every routine, table, variable and register is named, and the protocol and head control are documented in [`Printer_protocol.md`](Printer_protocol.md). What still needs a real printer is listed in its section 12.

## The board (IF-GBP-02)

![IF-GBP-02 board, head lines marked](hardware/IF-GBP-02_board_head_lines.jpg)

The owner's board, with the 16 head lines marked.

IC2 is the TMP87PM40AF microcontroller (the one-time-programmable version of the TMP87C840) with the 8 MHz crystal X1. IC3 is the 8K x 8 image SRAM. IC5 and IC6 are TD62593A drivers for the 16 head lines (P00–P17, QFP pins 3–18). The full schematic is in [RWeick/IF-GBP-02-Gameboy-Printer](https://github.com/RWeick/IF-GBP-02-Gameboy-Printer); the pin-by-pin use is in `symbols/sfr.csv`.

## Built-in self-test banner

Holding the front button while switching on (port P2.0 read low twice at boot) makes the printer print this 160 x 16 px band, stored in the ROM at 0xDDEE-0xE06D (640 bytes, Game Boy 2bpp tiles):

![Game Boy Printer self-test banner](printer_test_image.png)

## ROM layout

The whole ROM drawn as Game Boy 2bpp tiles (16 bytes per tile, 32 tiles = 0x200 bytes per row), each pixel row tinted by what its bytes are: code, `jp (PC+A)` jump tables, byte and word tables, the self-test graphics, the interrupt vectors and the unused 0xFF fill. Tiles are counted from 0x8000, so the self-test band, which starts at 0xDDEE, appears shifted down by 7 pixel rows. Regenerate with `python3 tools/rom_map.py`.

![ROM layout map as Game Boy tiles](rom_layout_map.png)

## Contents

| File | What it is |
|---|---|
| [`Printer_protocol.md`](Printer_protocol.md) | The Game Boy Printer protocol as the firmware implements it: packet format, commands, status bits, image memory and compression, print parameters, timeouts, self-test, emulator checklist |
| [`TMP87C840_Toshiba_printer_ROM.bin`](TMP87C840_Toshiba_printer_ROM.bin) | The 32 KB ROM dump (md5 `aa393ec87ccb4220200255ab5adf8ac9`), mapped at 0x8000-0xFFFF |
| [`src/`](src/) | Editable source tree (modules, includes, binary tables); `make` builds `build/printer.bin`, `make check` compares it with the ROM |
| [`Makefile`](Makefile) | `make`, `make check`, `make listing`, `make source` (regenerates `src/` from `symbols/`, overwriting edits) |
| [`TMP87C840_printer_rom.asm`](TMP87C840_printer_rom.asm) | Annotated disassembly of the 32 KB ROM, generated from `symbols/` by `tools/build_listing.py` (do not edit by hand) |
| [`symbols/`](symbols/) | Names of routines, tables, RAM variables, flag bits and registers, data block types, each tagged C / I / ? |
| [`tools/t870.py`](tools/t870.py) | TLCS-870 disassembler (written from MAME's `tlcs870d.cpp` opcode map) |
| [`tools/build_listing.py`](tools/build_listing.py) | Builds the listing from the symbol files; checks names, then reassembles the listing and compares the md5 |
| [`tools/t870asm.py`](tools/t870asm.py) | TLCS-870 assembler (source tree and listing): `python3 tools/t870asm.py src/main.asm out.bin` |
| [`tools/make_source.py`](tools/make_source.py) | Writes `src/` from the annotated listing |
| [`tools/trace.py`](tools/trace.py) | The first plain tracer (unnamed listing), kept for reference |
| [`tools/rom_map.py`](tools/rom_map.py) | Draws `rom_layout_map.png` from the ROM, the listing and `symbols/` |
| [`tools/coverage.py`](tools/coverage.py) | Runs the emulator scenarios and writes which code bytes run (`emulator/coverage.md`, about 25 min) |
| [`tools/trace_access.py`](tools/trace_access.py) | Counts, per routine, the emulator's reads and writes of RAM ranges during a print (used to settle the column double buffer) |
| [`tools/test_image.py`](tools/test_image.py) | Draws `printer_test_image.png` (the self-test image) from the ROM |
| [`tools/check_repo_consistency.py`](tools/check_repo_consistency.py) | Consistency check: quoted numbers, fresh generated files, links, builds (`--slow` re-runs the emulator checks) |
| [`emulator/`](emulator/) | Emulator that runs this ROM on an emulated TMP87C840 and talks to it like a Game Boy; `claims.py` checks the protocol reference against the firmware (27 checks, all matching); `pandocs_check.py` runs the cases of the Pan Docs comparison |
| [`hardware_tests/`](hardware_tests/) | An Arduino sketch that drives a real printer like a Game Boy, to check on hardware the statements that come from the code and the emulator, with the replies expected from the firmware (`hardware_tests/README.md`) |
| [`sniffs/`](sniffs/) | Real Game Boy ↔ printer captures (the Arduino sniffer below, no timestamps) replayed through the firmware: every reply compared, the games' protocol variants (`Printer_protocol.md` section 15) |
| [`real_datalogs/`](real_datalogs/) | The owner's logic-analyser captures (Saleae `.sal`, 24 MHz) of real Game Boys printing on a real printer, decoded and replayed through the firmware at the real time of every byte (`real_datalogs/README.md`, `Printer_protocol.md` section 16) |
| [`tools/sal_read.py`](tools/sal_read.py) | Reads a Saleae Logic 2 `.sal` capture without the Saleae software (from the Game Boy Camera disassembly) |
| [`tools/real_datalogs.py`](tools/real_datalogs.py) | Decodes the link bytes and packets of the `.sal` captures |
| [`tools/replay_datalogs.py`](tools/replay_datalogs.py), [`tools/datalog_replay_all.py`](tools/datalog_replay_all.py) | Replay a decoded session through the firmware at real time (one / all sessions) |
| [`tools/datalog_jobs.py`](tools/datalog_jobs.py), [`tools/datalog_mech_fit.py`](tools/datalog_mech_fit.py), [`tools/datalog_cam_fit.py`](tools/datalog_cam_fit.py) | The print jobs and their real end windows; the fit of their lengths (revolutions, motor speed per session); the emulated job lengths per cam revolution |
| [`tools/datalog_idle_reset.py`](tools/datalog_idle_reset.py), [`tools/datalog_line_errors.py`](tools/datalog_line_errors.py), [`tools/datalog_diff.py`](tools/datalog_diff.py), [`tools/datalog_report.py`](tools/datalog_report.py), [`tools/datalog_reply_bytes.py`](tools/datalog_reply_bytes.py), [`tools/datalog_images.py`](tools/datalog_images.py) | The idle reset measured on the real printers; the printer's serial-output errors; a replay's differences packet by packet; the report quoted in section 16; the first reply byte of every capture (section 3); the pictures a game sent, rebuilt from a capture (`real_datalogs/README.md`) |
| [`printer_test_image.png`](printer_test_image.png) | The built-in self-test image (ROM 0xDDEE-0xE06D, 160 x 16 px), drawn 4x by `tools/test_image.py` |
| [`rom_layout_map.png`](rom_layout_map.png) | ROM layout map: the 32 KB ROM as Game Boy tiles, tinted by code, jump tables, tables, graphics, vectors and fill |

All of this is AI work, from reading the code, running it in the emulator, the board schematic, real strobe measurements, the owner's real-time captures of 19 print sessions (`Printer_protocol.md` section 16), 25 tests run on the owner's printer with an Arduino, and captures of its mechanism and of one head line (`hardware_tests/`, sections 12, 16 and 17); the remaining points to check on real hardware are in `Printer_protocol.md` section 12. Where the firmware and the community reference (Pan Docs) disagree, `Printer_protocol.md` section 17 lists every point; the firmware is taken as the truth.

## Building

```
make          # build/printer.bin from src/
make check    # md5 must be aa393ec87ccb4220200255ab5adf8ac9
```

Building and checking the ROM needs only Python 3 (`make` is optional: `python3 tools/t870asm.py src/main.asm build/printer.bin` then `python3 tools/check_md5.py build/printer.bin aa393ec87ccb4220200255ab5adf8ac9`). The analysis tools also need numpy, and `tools/rom_map.py` and `tools/datalog_images.py` need Pillow (`pip install numpy pillow`).

## Disassembly status

| Level | State |
|---|---|
| L0 listing reassembles to the same md5 | done: `tools/t870asm.py` assembles the instruction and data text of the listing (ignoring the hex column, computing every address itself) to md5 `aa393ec87ccb4220200255ab5adf8ac9`; the build checks it every time |
| L1 every byte typed | done: code 16,220 B, jump tables 2,238 B, tables 6,263 B (3,883 B byte tables + 2,380 B word tables), fill 8,047 B |
| L2 code traced and run | done: all indirect jumps resolved; 97.6 % of the code bytes (15,825 of 16,220) run in the emulator's scenarios, the forced ones included (button feed, low battery, temperature error, cam-sensor faults, short and split compressed packets, a deferred Init with busy forced in RAM), and nothing runs outside the listing's code (`tools/coverage.py`, result and the never-run blocks in [`emulator/coverage.md`](emulator/coverage.md)); of the 395 bytes left, 192 are 64 three-byte saturation clamps of the head-energy sums (`ld WA,$FFFF`, `ld A,$64`) that no run reaches, not even an all-black picture at the top exposure with a cold head, the rest timing windows of the idle and receive code, the invalid mechanism states and the unused bit-reverse routine |
| L3 names | 172 ROM names, 77 RAM variables, 61 flag bits, 37 registers: 310 tagged C, 0 I, 0 ?; 886 short branch targets keep automatic labels |
| L4 RAM and registers in the source | done: every RAM variable, flag bit and register the code uses is named in the listing; elements inside named buffers are still written as raw addresses (`($B8)` is `RowHeat+1`) |
| L5 buildable tree | done: `src/` (10 modules, 2 include files, 14 binary tables) builds with `make`, and `make check` gives the ROM md5. All ROM addresses are symbolic; code inserted in three modules still gives a working firmware in the emulator (`emulator/relocation_test.py`) |
| L6 understanding | protocol verified in the emulator and on a real printer (`hardware_tests/`); strobe timing matches a real printer for black and dark grey (within 1 %; light grey is 1–10 % short), and one head line of the owner's printer dot by dot (14–27 µs median difference); the mechanism (encoder period, cam turn, cam window) is measured on the owner's printer; the head energy model (per-dot history, per-element heat, tick curves) and every table decoded; 0 inferred names left (`symbols/README.md`) |

## Sources

- The Game Boy Printer ROM provided by [Cristofer Cruz](https://github.com/cristofercruz) around 2021, big thanks to him. Whether it was a Seiko or a Hosiden series has since been lost to time. Either way, it was already dead, so no genuine hardware was destroyed in the process.
- The Toshiba TMP87C840 datasheet (`TMP87C840_Toshiba.pdf`), from the owner's source pack in [Game-Boy-Camera-disassembly](https://github.com/Raphael-Boichot/Game-Boy-Camera-disassembly) (`Source_material/Source_material.zip`): pinout, register maps, timers, serial interface, A/D converter.
- [MAME TLCS-870 core](https://github.com/mamedev/mame/tree/master/src/devices/cpu/tlcs870) (`tlcs870d.cpp`, `tlcs870*.cpp`, BSD-3-Clause): opcode map for `tools/t870.py`, and Toshiba's instruction and flag table quoted in its comments, used for the emulator CPU. No MAME code is included.
- [RWeick/IF-GBP-02-Gameboy-Printer](https://github.com/RWeick/IF-GBP-02-Gameboy-Printer): complete schematic, KiCad PCB and Gerbers of the printer board (IF-GBP-02); every MCU pin's net (head drivers, motor connector, sensors, thermistor, battery divider, power hold, link port).
- The owner's photos of the printer board (`hardware/`) and logic-analyser captures of the motor connector and one head line (`hardware_tests/captures/Mechanism_*.sal`, 2026-12-18): encoder period, cam turn, strobe on-times of the self-test banner.
- Scope measurements of the head strobes on a camera picture (1.56 / 1.20 / 0.96 ms for black / dark / light at exposure 64) made by [Furrtek](https://furrtek.org/?a=gbprinter&i=2) on another printer: the check of the head-energy model on a real picture.
- [Game-Boy-Camera-disassembly](https://github.com/Raphael-Boichot/Game-Boy-Camera-disassembly): the disassembly playbook (levels L0–L6) and the C / I / ? evidence tags followed here.
- [Game Boy Printer sniffer](https://github.com/mofosyne/GameboyPrinterSniffer): sniff packet communications between real Game Boy and real Game Boy Printer captured with an Arduino Uno.
- The owner's logic-analyser captures of real print sessions (`real_datalogs/`, Saleae Logic at 24 MHz, 2026-12-04/05), read with `tools/sal_read.py`, the `.sal` reader reverse-engineered in [Game-Boy-Camera-disassembly](https://github.com/Raphael-Boichot/Game-Boy-Camera-disassembly) (`tools/sal_read.py` there).

![](/Printer_datalogging.jpg)

Credits: Raphaël BOICHOT

Licence: GNU GPL v3 ([`LICENSE`](LICENSE)), the same as the Game Boy Camera disassembly. It covers this repository's own work (listing, source, tools, documents, captures); the printer ROM itself remains the property of Nintendo.
