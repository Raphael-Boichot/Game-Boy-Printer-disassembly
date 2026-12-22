# Symbol files

`tools/build_listing.py` reads these files and writes `../TMP87C840_printer_rom.asm`. Edit the CSVs, never the listing.

| File | Columns | Content |
|---|---|---|
| `sfr.csv` | addr, name, desc | special function registers 0x00–0x3F (names and meanings from the TMP87C840 datasheet; port bit meanings from the firmware) |
| `ram.csv` | addr, size, name, tag, desc | RAM variables and buffers (0x0040–0x043F) and the SIO2 buffer |
| `ram_bits.csv` | addr, bit, name, tag, desc | named flag bits; shown as a comment on every bit instruction |
| `rom_names.csv` | addr, name, tag, note | routines, labels, jump-table states and data tables |
| `rom_types.csv` | start, end, type, width, tag, note | data blocks: `words`, `bytes` (row width), `fill` |
| `roots.csv` | addr, reason | extra code entry points for the tracer |
| `comments.txt` | `@ ADDR` then text lines | comment block printed above each routine (what it does, inputs and outputs, when it runs); the build adds a `Called by:` line from the traced call sites |

Tags: **C** = code-traced, reproduced by running the firmware in `../emulator/`, or seen on a real printer; **I** = inferred; **?** = doubt (name is a placeholder).

The build stops on a duplicate name, a name that is not on an instruction or block start, a data block that overlaps traced code, a byte round trip that does not give the ROM back, or a reassembly of the listing text (`tools/t870asm.py`) that does not give md5 `aa393ec87ccb4220200255ab5adf8ac9`. Short branch targets inside routines keep automatic names (`Lxxxx`, `Jxxxx` for jump-table targets).

Board check: the owner's photos and the complete schematic and PCB of the IF-GBP-02 board ([RWeick/IF-GBP-02-Gameboy-Printer](https://github.com/RWeick/IF-GBP-02-Gameboy-Printer)) give every MCU pin's net; the pin descriptions in `sfr.csv` come from it. The firmware meaning of each signal is checked in the emulator. P5.3 is the only port bit whose effect is inferred: the firmware clears it on low battery (seen in the emulator) and after 27 encoder pulses while idle; on the schematic it drives the latch of the head supply, which also lights LED1.

## Names not yet tagged C (4)

| Kind | Address | Name | Tag | Note |
|---|---|---|---|---|
| bit | 0070.0 | `LineReady` | I | column data prepared |
| bit | 0070.1 | `LineFetch` | I | line buffer refill pending |
| bit | 00E0.2 | `DecodeStarted` | I | decoder initialised for the packet |
| bit | 00E1.6 | `InitDeferred` | I | Init accepted while a job other than the button feed was starting: run when the job ends |
