# Game Boy Printer firmware: protocol reference

*Reverse-engineered from the printer's mask ROM (Toshiba TMP87C840, 32 KB, `TMP87C840_Toshiba_printer_ROM.bin`, md5 `aa393ec87ccb4220200255ab5adf8ac9`). Started 2026-10-25; the disassembly was finished on 2026-11-02, the real-printer checks of sections 15–17 were added on 2026-12-04/06. AI work: written from static reading of the code, then checked by running this ROM in a TLCS-870 emulator (`emulator/`, section 14), against strobe measurements on a real printer by [Furrtek](https://furrtek.org/?a=gbprinter&i=2), against the owner's captures of real games printing (sections 15 and 16), and on the owner's printer driven by an Arduino tester (`hardware_tests/`). The points that still need a real printer are listed in section 12.*

Evidence tags as in the [Game Boy Camera disassembly](https://github.com/Raphael-Boichot/Game-Boy-Camera-disassembly): **C** = code-traced (read in straight-line code), reproduced by running the firmware in the emulator, or seen on a real printer (the sentence names the source: code, emulator, analyser, tester), **I** = inferred, **?** = inconclusive. Section 12 gives the tag of each group of findings; section 14 lists what the emulator reproduced.

This document derives the Game Boy Printer protocol from the printer's own firmware. It confirms the documented protocol and adds the edge cases an accurate emulator (for example a BGB print interceptor) needs. All addresses are CPU addresses in the ROM (0x8000–0xFFFF) unless they are below 0x1000, which are RAM or registers.

---

## 1. At a glance

| Topic | Firmware behaviour | Where |
|---|---|---|
| Sync | two separate bytes, 0x88 then 0x33, each tested on its own (not a 16-bit word). A bad first **or second** byte puts the printer in "reply 0xFF" mode until the line goes quiet, and **posts an Init if the printer is not printing** (section 9) | B38A, B3BF |
| Header | command, compression flag, length as two bytes, **low byte first** (640 = `80 02`) | B3E2–B4C2 |
| Checksum | sum of command, compression, both length bytes and every payload byte, kept modulo 0x10000; sent as two bytes, **low byte first** | accumulator at 0x414 |
| Reply | `0x81` then the status byte, in the two byte slots after the checksum | B691 |
| Commands | 0x01 init, 0x02 print, 0x04 data, 0x08 break (stops printing), 0x0F status; any other value is acknowledged and ignored | B4DA–B77B |
| Payload limit | length must be < 0x400 (1024) | B510, B76A |
| Compression | flag must be 0 or 1. RLE: control byte < 0x80 → c+1 literal bytes; ≥ 0x80 → next byte repeated (c − 0x80) + 2 times | B576, A4DF |
| Image memory | 9 slots × 640 bytes = 0x1680 bytes, in external SRAM | A36F |
| Status bits | 0x01 checksum, 0x02 busy, 0x04 image data full (= end-of-data received), 0x08 unprocessed data, 0x10 packet error, 0x20 paper jam, 0x40 other error, 0x80 low battery | register 0x7C, stored bit-reversed |
| Checksum flag lag | the status byte is built **before** the checksum is compared, so bit 0x01 describes the **previous** packet | B62F vs B67C |
| Print preconditions | Print needs an empty data packet first and at least 4 argument bytes; otherwise packet error and nothing prints | B74F |
| Palette 0x00 | means "no remapping", identical to 0xE4 | 8EC8 |
| Inter-byte timeout | hardware timer TC4 restarted on every byte; if it expires mid-packet, the packet is aborted and its data rolled back | vector FFEA → B99E |
| Idle reset | 12–13 main-loop ticks (≈123–133 ms at 8 MHz) with no byte while not busy clear the image-memory pointers and the status, as an Init would | 82DC |
| Inter-byte limit | 20 × 2048 / fc = 5.12 ms from the end of one byte to the end of the next (8 MHz crystal), so the silence between two bytes may be 5.12 ms minus one byte time | TC4 |
| Power-on lockout | until the mechanism has finished its start-up sequence, every packet is answered 0xFF | B399 |

---

## 2. Firmware and hardware

The printer runs a **Toshiba TLCS-870** 8-bit microcontroller, not a Z80/SM83. The 32 KB ROM is mapped at 0x8000–0xFFFF; reset vector 0xFFFE → 0x8000. Code and data end at 0xE070; 0xE071–0xFFDF (8,047 bytes, including the unused CALLV table at 0xFFC0) is 0xFF fill, and the interrupt vectors fill 0xFFE0–0xFFFF. Register names follow MAME's TMP87PH40AN model (the one-time-programmable version of the same chip) and the Toshiba datasheet (`TMP87C840_Toshiba.pdf`, a scan, not in this repository: it is in the owner's source pack, README Sources); the register addresses, the timer clocks, the watchdog codes, the SIO and ADC control bits and the register-bank layout were checked against its figures.

Boot (0x8000): `di`, `ld SP,$043F`, watchdog disabled for the boot by writing 0xB1 to WDTCR2 (0x35), ports configured, RAM 0x0048–0x043F cleared, SRAM test, timers and SIO2 configured, ADC battery check, the watchdog enabled again (WDTCR1 = 0x0F at 80D2: it resets the chip on expiry), then the main loop at 0x80D5, which clears it (0x4E) at the start of every pass, as do the decoder loops (A327, A34B).

| Resource | Address | Use |
|---|---|---|
| SFRs | 0x00–0x3F | ports, timers, ADC, SIO, interrupt control |
| Internal RAM | 0x0040–0x043F | variables, register banks; stack top 0x043F |
| Line buffer | 0x0100–0x023F | image data being printed (filled from SRAM in 32-byte chunks) |
| Packet header copy | 0x03EC–0x03EF | command, compression, length lo, length hi |
| Print arguments | 0x03F0–0x03F3 | first 4 payload bytes of non-data packets |
| Receive ring buffer | 0x03F4–0x0413 | 32 bytes; write pointer 0xDC, read pointer 0xDE |
| Checksum / byte counter | 0x0414 / 0x0416 | running 16-bit sum, payload bytes left |
| Status register | 0x007C | internal, bit-reversed status byte |
| SIO2 buffer | 0x0FF8–0x0FFF | Game Boy link (receive and transmit) |
| External image SRAM | IC3 (LH5164 / LC3564, 8K x 8): P3 = A0–A7, P4.0–4.4 = A8–A12, P7 = D0–D7, P2.1 /WE, P2.2 /CE1, P5.4 /OE | 0x1680 bytes used. Read routine A48F, write routine A4A4 |
| ADC channel 0 | ADCCR 0x0E = 0x00, result 0x0F | thermistor TH1 on P60 (to GND, 10 kΩ pull-up): outside 0x35–0xD7 → "other error" (0x40); indexes the heat-time tables (colder = higher reading = longer strobes) |
| ADC channel 1 | ADCCR 0x0E = 0x01 | battery through the divider R26/R27 on P61; ≤ 0x7E → "low battery" |
| Port P2 bit 0 | 0x02 bit 0 | front button SW1 (P20, also the INT5 pin: wakes the CPU from idle) |
| Port P5 | 0x05 | bit0 encoder (CN1 pin 3 through Q10, INT3); bit1 cam sensor (CN1 pin 5, INT4); bit2 motor (Q6–Q9 drive CN1 pin 2: 0 = run, 1 = brake); bit3 power hold (supply of the head and LED1; cleared on low battery and, in the idle state, after 27 encoder pulses with no job (section 9); its effect is inferred) |
| Motor connector CN1 | 6 pins, from the schematic and PCB of [RWeick/IF-GBP-02-Gameboy-Printer](https://github.com/RWeick/IF-GBP-02-Gameboy-Printer); the column of six pads at the lower right of `hardware/IF-GBP-02_board_head_lines.jpg`, pin 1 at the bottom | 1 VCC (+5 V); 2 motor drive (Q6 to VCC, Q7 to GND); 3 encoder (through R32 to Q10, collector to P50 with pull-up R30); 4 GND; 5 cam sensor (P51, pull-up R29); 6 GND. All six are 0–5 V; the battery voltage stays on the supply side. The motor runs from the 5 V rail, so its speed does not follow the batteries: 3.89–3.97 ms per encoder pulse from 6 to 9 V on the owner's printer (`hardware_tests/results/mechanism.md`) |
| Ports P0/P1 | 0x00/0x01 (QFP pins 3–18) | the 16 head strobe lines, one per band row, written from tables by the TC1 interrupt; P00–P07 → TD62593A IC6 → head connector CN2 pins 18–11, P10–P17 → IC5 → CN2 pins 10–3; CN2 pins 1–2 = head supply |

### Interrupt vectors

| Vector | Source | Handler | Role |
|---|---|---|---|
| FFFE | Reset | 8000 | boot, self tests, main loop |
| FFE4 | SIO2 | B373 | packet receiver (coroutine) |
| FFEA | TC4 (8-bit timer) | B99E | inter-byte timeout: aborts the current packet |
| FFE2 | TC2 (16-bit timer) | B370 | main-loop tick (sets flag E0.7) |
| FFF6 | TC1 (16-bit timer) | AA7E | strobe tick: writes the next tick bytes to P0/P1 (33 ticks per burst); battery sample under load |
| FFEE | TC3 (8-bit timer) | AAC0 | battery check under load (ADC channel 1) |
| FFE6 / FFE8 | INT4 / INT3 | AAE7 / AAED | cam sensor (motor connector CN1 pin 5) / paper-motor encoder (CN1 pin 3 through Q10): one strobe burst and one mechanism step per encoder pulse |
| FFE0 | INT5 | AAE6 | `reti`: the front button (P20 = INT5 pin) only wakes the CPU from idle |
| others | — | E06E / E06F | `reti` / `retn` |

The CALLV vector table (0xFFC0–0xFFDF) is unused (all 0xFF).

### The receiver is a coroutine

The SIO2 interrupt handler (B373) switches to register bank 3, then:

- If flag `D9.0` is clear, it starts a new packet (B38A).
- If it is set, it jumps to the address saved in 0xD7.

Whenever the receiver needs the next byte it calls B9B4. That routine sets `D9.0`, pops its own return address into 0xD7 and executes `reti`. The whole packet parser is therefore written as straight-line code that "waits" for bytes without ever blocking the main loop.

---

## 3. Link layer

The printer is the clocked side (the Game Boy drives the clock), and its serial port shifts least-significant bit first. The Game Boy shifts most-significant bit first, so:

- **Three views of one byte.** The *protocol value* is the byte as the Game Boy program sends or reads it. On the *wire* the Game Boy puts it out most-significant bit first. The printer's serial port shifts the first bit it receives into bit 0, so its *buffer* (0x0FF8) holds the protocol value with its bits in reverse order.
- **Received bytes.** The two sync bytes are compared as they sit in the buffer, against 0x11 and 0xCC (0x88 and 0x33 reversed: B392, B3AF). Every later byte (header, payload, checksum, arguments) is put back into the protocol value by an 8-step `shrc A` / `rolc W` loop (for example B5A9–B5C1 for payload bytes) before it is stored or added to the checksum.
- **Transmitted bytes are not reversed by the program.** The firmware keeps its status register (0x7C) already in reversed order: internal bit *k* = protocol bit *7−k*. The serial port then sends bit 0 first, which the Game Boy takes as its most-significant bit, so the Game Boy reads the protocol value. `0x81` is the same in both orders.
- **Worked example, receiving.** The Game Boy sends 0x88 = `1000 1000`. Wire order: 1, 0, 0, 0, 1, 0, 0, 0. The first bit lands in bit 0, so the buffer holds `0001 0001` = 0x11, which `cmp A,$11` accepts. A command byte 0x04 (`0000 0100`) arrives as 0x20 in the buffer and leaves the loop as 0x04.
- **Worked example, sending.** Status "unprocessed data" is protocol 0x08 (bit 3). The firmware sets internal bit 4, so 0x7C holds 0x10 = `0001 0000`. The port sends bit 0 first: 0, 0, 0, 0, 1, 0, 0, 0. The Game Boy shifts these in from its most-significant bit and reads `0000 1000` = 0x08.
- **Ordinary bytes:** after reading each byte the firmware writes 0x00 into the buffer, so the Game Boy reads 0x00 for every byte except the two reply slots (and 0xFF in sync-loss mode).
- **Reply timing:** right after the second checksum byte arrives, the firmware puts `0x81` and the status byte in a 2-byte transmit queue (SIO2CR1 0x22 = 0x67, SIO2CR2 0x23 = 0x01, 0x22 = 0xA7). They go out in the next two byte exchanges; the queue is then reset to one byte (0x23 = 0x00).
- **The only bytes the printer sends** are 0x00 (every byte of a packet, outside the reply), 0xFF (sync-loss mode and the start-up lockout) and `0x81` followed by the status: `Rx_Reply` writes the constant `0x81`, and no code path writes anything else into the serial buffer. **There is no 0x80 reply** (some sources list one); a Game Boy that reads 0x80, 0x01, 0x40 or 0xC0 read a damaged byte. In every capture of this repository (the games of section 16 and the hardware tester, `real_datalogs/decoded/reply_bytes.csv`), the first reply byte was `81` in 18,030 packets and `FF` in 491; `C0` (173), `01` (134) and `40` (48) are a `81` read late while printing (loaded after the reader's first edge) by a fast reader: the games at double speed (Hamster Club) and the tester at 12.4 kHz (the Hamster Club effect, section 16.1), and `80` (3) is a `FF` read the same way, all three in the tester's captures while the printer was answering `FF` (section 16).
- **Inter-byte timeout:** timer TC4 (reload 0x14) is stopped and restarted (TC4CR 0x1C = 0xC0, then 0xD0) after every byte. If it expires, handler B99E:
  - clears the coroutine flag, so the next byte must be a fresh 0x88;
  - resets the transmit queue;
  - sets `DA.7`, so a data packet in progress is rolled back;
  - clears `D9.7` ("packet in progress").

  With TC4CR = 0xD0 (clock fc/2¹¹) and the 8 MHz crystal this is 20 × 256 µs = **5.12 ms**. The timer runs from the end of one byte to the end of the next, so the silence allowed between two bytes is 5.12 ms minus the next byte's own time: 3.92 ms in the emulator, whose bytes take 1.2 ms (section 14); about 4.1 ms with a Game Boy at normal speed (8 bits of 122 µs), about 4.5 ms with the tester (8 bits of 80.7 µs). The owner's printer accepted a 4 ms pause and refused a 7 ms one (tester test 13).
- **Activity counter:** every byte reloads the counter at 0x041C with 0xF3. The main loop increments it once per tick while the printer is **not** busy; when it wraps to 0 (13 ticks of silence; one tick = TREG2 10 × fc/2¹³ = 10.24 ms, so 123–133 ms after the last byte, depending on where the silence starts against the tick: 124–134 ms in the emulator's runs, 124–125 ms on the owner's printer, hardware tester test 16) the receive state is reset (section 9). Every byte counts as activity, so a Game Boy that keeps polling status never triggers it.

---

## 4. Packet format

| # | Game Boy sends | Printer returns | Firmware handling |
|---|---|---|---|
| 0 | 0x88 | 0x00 | anything else → sync-loss mode (section 9) |
| 1 | 0x33 | 0x00 | anything else → sync-loss mode, as for byte 0 |
| 2 | command | 0x00 | stored at 0x3EC; checksum starts here |
| 3 | compression (0/1) | 0x00 | 0x3ED; summed |
| 4 | length low | 0x00 | 0x3EE; summed |
| 5 | length high | 0x00 | 0x3EF; summed |
| 6 … 5+n | payload | 0x00 | data → ring buffer; other commands → first 4 bytes to 0x3F0–0x3F3, rest only summed |
| 6+n | checksum low | 0x00 | subtracted from the sum |
| 7+n | checksum high | 0x00 | compared; the reply has already been prepared |
| 8+n | 0x00 | **0x81** | "printer present" |
| 9+n | 0x00 | **status** | the 0x7C value from before the checksum compare (masks in section 6) |

Byte order:

- The link carries only single bytes; nothing is sent as a 16-bit unit. Every value wider than 8 bits (the length and the checksum) is sent as two bytes, **low byte first**, high byte second.
- Length: byte 4 goes to 0x3EE, byte 5 to 0x3EF, and the receiver reads them back as one word (`ld WA,(DE)` at B4D0). The TLCS-870 keeps the low byte at the lower address (the reset vector at 0xFFFE is stored `00 80` for 0x8000), so byte 4 is the low byte. A 640-byte packet has `80 02` in bytes 4–5.
- Checksum: the low byte (byte 6+n) is loaded as `00:byte` and subtracted from the running sum (B612–B61C); the high byte (byte 7+n) is loaded as `byte:00` and subtracted (B670–B67A); the packet is good when the result is 0.

Checksum rules:

- Sum of bytes 2…5+n (command, compression, length low, length high, payload), each added as an unsigned byte to a 16-bit accumulator that wraps at 0x10000, compared against the value in bytes 6+n (low) and 7+n (high).
- The sync bytes are not summed.
- The checksum covers the header and payload even when the payload is discarded (oversized, unknown command, packet error).
- Exception: a packet ignored while busy (data, Init or an unknown command while busy, Print while a print is running; B916). Its payload is not summed and its two checksum bytes are read without a compare, so it neither sets nor clears 0x01.
- On a mismatch, `7C.7` (status 0x01) is set **after** the reply is prepared, so the Game Boy sees it in the **next** reply.
- A bad checksum on any command other than 0x02 or 0x08 also clears "image data full" (0x04).
- A bad checksum (or packet error) on a data packet rolls back the stored data (section 7). The rollback uses the current packet's result, not the lagged one.

---

## 5. Commands

The receiver validates the command while the packet arrives, sends the reply, and only then posts a request to the main loop (flags `DB.7` init, `DB.6` print, `DB.5` break, `DB.4` status). A request is posted only if the current packet's checksum was good and it raised no packet error: `Rx_PostCommand` (B6C9) runs after the compare at B67C, so only the status byte of the reply lags by one packet. Every command except 0x0F starts by clearing the packet-error flag (`DA.0`).

| Cmd | Name | Accepted when | Effect | Rejected when |
|---|---|---|---|---|
| 0x01 | Init | not busy (`Status.6`, B4F3) | clears the image-memory pointers (not the memory itself, section 7), "image data full", "unprocessed data" (unless jammed), packet error, break flag, copy count | while busy (printing or feeding): payload dropped, **"unprocessed data" (0x08) set** in that reply, no init; length ≥ 0x400 → packet error, no init. Not busy when its header arrived but busy when it ends (a Print just before): deferred to the end of the job (`InitDeferred`, B6F4) |
| 0x02 | Print | not printing, empty data packet already received, length ≥ 4 | main loop takes the 4 arguments (section 8) and starts; clears "unprocessed data" (not when it is a feed-only Print: 0 copies or no image data) | no end-of-data packet, or length < 4 or ≥ 0x400 → packet error; while printing → ignored |
| 0x04 | Data (len > 0) | not busy (`Status.6`, B505), no end-of-data yet, compression 0/1, length < 0x400, no Break block | payload streamed into image memory | after end-of-data, compression > 1, while the Break block is set → packet error; while busy (printing, feeding, homing) → ignored |
| 0x04 | Data (len = 0) | compression = 0, first one since init | sets "image data full" (0x04) = end of data; enables Print | a second empty packet, or compression ≠ 0 → packet error |
| 0x08 | Break | always | during a job: stops it, clears busy and "unprocessed data". A Break during a Print job (`JobFlags.Printing`: its margins included) also blocks data packets (packet error) until the next Init or the idle reset; a Break during a feed-only job or a button feed (`Feeding`), during homing or while idle does nothing of the kind (`Cmd_Break`, 85FD). On a real printer (hardware tester): data 7 ms after a Break while idle was accepted (test 22); after a Break while a band printed, the printer finished that band and answered data with a packet error (`81 14`) until a silence long enough for the idle reset (the tester waited 300 ms), then accepted it (test 25) | length ≥ 0x400 → packet error |
| 0x0F | Status / NUL | always | reply only; if not printing and not jammed, also clears "unprocessed data" | length ≥ 0x400 → packet error |
| other | — | — | checksummed and acknowledged with a normal reply; nothing else happens | — |

Notes:

- Commands 0x01, 0x02, 0x08 and 0x0F may carry a payload; up to 4 bytes are kept (`PktArgs`) and the rest only summed. An unknown command's payload, and that of an Init while busy or a Print while printing, is only summed. Init, Print, Break and status packets of 0x400 bytes or more are packet errors; an unknown command has no length limit.
- **Data after a print, without Init:** the Print command sets flag `E1.0`. The next data packet then either:
  - starts a new image automatically (memory pointers reset), if nothing is unprocessed; or
  - is abandoned before its first payload byte (reply 0xFF; the remaining bytes then hit sync-loss mode), if "unprocessed data" is set.

  "Unprocessed data" survives the end of a job (only a status poll, Init, a Break during a job or the idle reset clears it), so a game that sent Init while the printer was busy (which sets 0x08) and then streams data right after the job gets `FF FF`: the real printer does this in the Asteroids capture, twice (section 15). In the emulator the data is abandoned when it comes within about 120 ms of the previous packet, and accepted after a longer gap (the idle reset has cleared 0x08 by then). An abandoned packet also clears the state by itself: its first payload byte is not `88`, so it enters sync-loss mode, which posts an Init while the printer is idle (`Rx_SyncLost`, B3C2); the next data packet, even 10 ms later, is accepted (emulator).
- **Init in the first ~10 ms after Print** (before busy is set) is carried out at once (status 0x00) and the print still runs; an Init whose header arrives before busy is set and whose end arrives after is neither run nor refused but deferred to the end of the job (`InitDeferred`, B6F4; emulator: an Init 10 ms after the Print packet); from about 15–20 ms on it is refused and sets 0x08 (emulator; on a real printer, hardware tester test 18: an Init 5.8 ms after the end of the Print packet replied `00` and the band printed, with the polls showing `02` (busy without 0x04); an Init 40.9 ms after it replied `0A` and the polls showed `0E`).
- **Oversized data (length ≥ 0x400):** uncompressed → packet error and payload discarded; compressed → payload silently discarded, no error flag.

---

## 6. Status byte

The status byte is the internal register 0x7C sent without reversal, so its bits arrive mirrored. The battery check proves it: a battery ADC reading ≤ 0x7E sets internal bit 0, which the Game Boy sees as **0x80 Low battery**. The checksum compare sets internal bit 7, which is **0x01 Checksum error**.

| Protocol bit | Internal | Meaning | Set by | Cleared by |
|---|---|---|---|---|
| 0x01 | 7C.7 | checksum error | checksum mismatch (seen in the **next** reply) | next packet with a good checksum |
| 0x02 | 7C.6 | busy / printing | start-up homing (868A), feed (86C0), feed button (86D9), print with or without a top margin (8D6B, 8D78) | end of job, break, jam abort |
| 0x04 | 7C.5 | image data full | empty data packet | init, idle reset, bad checksum on a non-print/break packet, jam abort, a data packet after a print (a new image, B54B) |
| 0x08 | 7C.4 | unprocessed data | data committed to memory (A39B); init while busy (B4F9); jam abort | print accepted (not a feed-only Print), init, status poll while not printing, Break during a job, idle reset (none of these while jammed). **Not** the normal end of a job: an Init refused during a print leaves 0x08 set after it (B4F9; the clear at 862B is on the Break path only) |
| 0x10 | 7C.3 | packet error | current packet broke a rule (copied from `DA.0` just before the reply) | next non-status packet |
| 0x20 | 7C.2 | paper jam | mechanism timeout during printing/feeding (8368, 8553) | never: sticky until power-off |
| 0x40 | 7C.1 | other error | head temperature ADC outside 0x35–0xD7; SRAM test failure at boot (but then the start-up homing never runs, so the Game Boy only ever sees `FF FF`, section 9) | never: sticky |
| 0x80 | 7C.0 | low battery | battery ADC ≤ 0x7E during operation (a low battery at power-on instead leaves the printer locked out, answering 0xFF: section 9) | never: sticky |

Masks applied while building the reply (B62F–B646):

- The reply to the empty data packet hides 0x04 (flag `71.1`) until the next status poll clears that flag.
- The reply to an accepted data packet never shows 0x02.
- Low battery (0x80) is withheld while flag `D9.1` is set: after detection, `LowBatHoldTimer` counts from 0x6D up to its wrap, one step per main tick while the mechanism is idle (8391–839D), so 147 ticks; in the emulator the first reply with 0x80 comes 1.24 s after the detection. During a job the count waits for the mechanism to stop.

A jam abort (paper not detected in time) sets 0x20 and 0x08, clears 0x04 and 0x02, and returns the mechanism state machine to idle.

### Typical sequence (observed by running the firmware)

| Packet | Reply status | Why |
|---|---|---|
| Init | 0x00 | clean state |
| Data #1 | 0x00 | the main loop commits the data after the reply |
| Data #2…#n | 0x08 | earlier data now unprocessed |
| Empty data | 0x08 | 0x04 masked in this reply |
| Print | 0x08 | 0x04 is still masked (flag `71.1` is cleared only by a status poll); printing starts after the reply |
| Status, < 26 ms after Print | 0x04 | busy is set 26 ms after the Print command |
| Status (printing) | 0x06 | busy + full |
| Status (done) | 0x04 | busy cleared; full stays until init or idle reset |

---

## 7. Image memory and compression

The serial interrupt only fills the 32-byte ring buffer. The main loop (A2ED–A406) decodes it into external SRAM through the RLE decoder at A4C0.

- **Slots.** Memory is filled 640 bytes (one 160×16 band) at a time: slot base in 0xE2, offset in 0xE4, total valid bytes in 0x85. At 0x1680 (9 slots) the memory is full: flag `71.0` is set and later data packets are no longer decoded (their bytes are left in the ring buffer and overwritten). Their replies still look normal. "Image data full" (0x04) is **not** set by this; only the empty data packet sets it.
- **Uncompressed packets** are appended byte after byte, each byte at the place `Tab_SramLayout` (0xA57E) gives it inside its 640-byte slot: tile n of the band's upper tile row goes to offset 32n and tile n of the lower row to 32n + 16, so each 32-byte group of a slot is one column of two stacked tiles, the order the print engine reads (`Sram_StorePos`, A564; the self-test image is laid out the same way by hand in DDAD). The slot advances every 640 bytes, so a long packet spills into the next slot. A short packet is **not** padded: the next packet continues at the same offset.
- **Compressed packets** use the RLE scheme below, which matches the community documentation:
  - control byte `c` < 0x80 → copy the next `c + 1` bytes;
  - control byte `c` ≥ 0x80 → repeat the next byte `c − 0x7E` times (= (c & 0x7F) + 2).
- **Compression quirks:**
  - The run state is reset whenever a slot fills, so a run that crosses a 640-byte boundary is cut short: the rest of a repeat count is lost, and the remaining bytes of a literal run are then read as control bytes.
  - At the end of a compressed packet, the rest of the current slot is padded with 0x00 up to 640 bytes, so every compressed packet occupies whole slots.
  - The compression flag is sampled per packet.
  - **A compressed packet is expanded after it has been received, and a data packet sent too soon after it damages both.** The receiver only puts the bytes in the 32-byte ring; the main loop expands the runs at its own pace and commits the packet (0x08) when it is done. A data packet that arrives meanwhile is not started as a new decode (`Data_Main` goes straight back to `Data_Loop` while `DecodeFlags.1` is set), and its bytes go into the same ring, which has no overflow check. While a long run is being written out, the new bytes overwrite the control bytes of the compressed packet that were not read yet, so those runs are lost; the new bytes are then decoded in the compressed packet's mode, as RLE, until the 640-byte slot is full, and only then in their own mode; the second band is short of the bytes this used up, and its end shows what the memory held before. On a real printer (hardware tester, tests 8 and 15: 640 bytes of black compressed as five runs `FE FF`, then an uncompressed light grey packet), the band printed black for 3 of the 5 runs (24 tiles: the upper tile row and 4 tiles of the lower one) when the light grey packet followed 7.0 or 12.2 ms after the compressed one, for 4 runs (32 tiles) after 27.4 ms, and whole after 107.5 ms; the rest of the band was white, because the light grey bytes `FF 00` read as RLE mean "repeat `00` 129 times". The emulator reproduces it with a faster decoder (3 runs at 7.0 ms, 4 at 12.2 ms, all 5 from 27.4 ms): its cycle counts are rough. A game should leave about 100 ms after a compressed packet with long runs. The Game Boy Camera sends no compressed packets.
- **Rollback.** At the start of each data packet, and again at every 640-byte slot boundary (`Data_StoreByte`), the pointers (0xE2, 0x85, 0xE4) are saved (to 0xEA/0xEC/0xEE). They are restored, discarding the packet back to the last saved point (so a bad packet that crossed a slot boundary keeps its first slot: code-read, not run), if:
  - the packet had a checksum error or packet error (`7C & 0x88` → `DA.7`);
  - it arrived while busy;
  - the inter-byte timeout fired.
- **"Unprocessed data" (0x08)** is set when a packet's data has been fully committed, which happens after its reply.
- **No overflow check on the ring buffer.** The decoder must keep up with the link, which it does at Game Boy speeds, except while it writes out the long runs of a compressed packet (above).
- **Printing** reads SRAM from 0x83 up to 0x85 in 32-byte chunks into the line buffer at 0x0100–0x023F.
- **Only whole bands print cleanly.** Printing always runs in whole 16-row bands, rounding the stored length up. The image memory is never cleared (Init and the idle reset only reset pointers), so the rest of a partial last band is whatever the memory already held. Examples:
  - after a job of `0x11` / `0x22` packets, a 700-byte packet of `0xFF` prints a second band made of 60 new bytes and 580 bytes of `0x22` from the previous job;
  - right after power-on the leftover is the SRAM test pattern (00, 01 … FF repeating), which prints as stripes.

  So only uncompressed data in multiples of 640 bytes prints correctly. Compressed packets avoid this, because each one is padded with zeros to whole slots. Emulator, and confirmed on a real printer by the owner: lengths that are not a multiple of 640 print glitches from what was left in memory.
- **Packet length limits in practice:**

  | Data packets (uncompressed) | Stored | Printed |
  |---|---|---|
  | 1 × 1024 | nothing (reply `0x10`) | nothing |
  | 1 × 700, 1000 or 1023 | all of it | 2 bands |
  | 2 × 1000 | 2,000 bytes | 4 bands |
  | 6 × 1023 | 5,760 bytes (memory full; the rest dropped without an error) | 9 bands |

  A compressed packet of 1024 bytes or more is dropped silently (no error), and nothing prints.

---

## 8. Print parameters (the 4 payload bytes of command 0x02)

Parsed by the main loop at 85AB. A print request is silently dropped if a print is already running (`E1.1`/`E1.2`) or a data packet is still being decoded (`E0.1`).

| Byte | Meaning | Firmware handling |
|---|---|---|
| 0 | number of sheets / copies | stored at 0xE9. **0 → feed only** (also when no image data is stored). Non-zero values are decremented by the print state machine (B21A, B283, B35E), which repeats the job while the count is non-zero |
| 1 | margins | high nibble → feed before printing (0x7D, state 0x14); low nibble → feed after printing (0x7F → 0x80). In the feed-only case the low nibble is the feed amount (0x81; 0 → no feed). Units are the mechanism's feed steps |
| 2 | palette | 0x00 → no remapping (same as 0xE4). Otherwise a 2-bit pixel value *v* prints as `(palette >> 2v) & 3`, so pixel 3 → bits 7–6, pixel 0 → bits 1–0 (8EC8) |
| 3 | exposure (darkness) | values > 0x7F are replaced by 0x40. See below |

### Exposure → head on-time

The exposure byte sets how long the head's heating dots stay on while the paper slides past. Exposure indexes a 128-entry table at **0xCFF6** that gives a signed offset:

| Exposure | Offset |
|---|---|
| 0x00–0x06 | −16 |
| … (one step every 7 values up to 0x37; 0x38–0x3B = −8; then one step every 8 values) | … |
| 0x3C–0x43 (default 0x40) | −7 |
| 0x6C–0x73 | −1 |
| 0x74–0x7B | 0 |
| 0x7C–0x7F | +1 |

When the job starts (871D), the firmware reads the head temperature on ADC channel 0 and computes:

- the base on-time from the 256-entry table at **0xCEF6** (by temperature);
- heat time `0x78` = base + exposure offset;
- the white-dot cooling step from `Tab_IdleCoolByTemp` (**0xD076**, by temperature) → 0xF9 (`IdleCool`, used by the head energy model below).

A temperature reading outside 0x35–0xD7 aborts with "other error" instead. Hotter heads get shorter pulses; the exposure byte only shifts that curve.

How the head is driven (from the code, reproduced in the emulator, timing checked against the owner's printer, `hardware_tests/results/mechanism.md` and `strobes.md`, and, on a real picture, against [Furrtek](https://furrtek.org/?a=gbprinter&i=2)'s scope measurements on a second printer):

- Each encoder pulse (INT3) starts one strobe **burst**: 33 ticks of timer TC1, each `TREG1A` µs long (about 95–103 µs at exposure 0x40). On every tick the TC1 handler writes the next pair of bytes from two RAM tables (0x0360/0x0383 or 0x03A6/0x03C9, used alternately) to ports P0 and P1. The 16 port lines stay on for as many ticks as the dot's grey level needs.
- A 640-byte band (16 pixel rows) takes **160 bursts, one per pixel column**. The 16 strobe lines are the band's 16 rows (P0.0 = row 0 … P1.7 = row 15), so each burst prints one 16-dot column and the head sweeps across the 160 columns. In the emulator a black top row lights line P0.0 in all 160 bursts, and a black left column lights all 16 lines in burst 0 only. Bursts are one encoder pulse apart, 3.92 ms in the emulator (one pixel column: 3.89–3.97 ms on the owner's printer, `hardware_tests/results/mechanism.md`), and a full 9-band picture takes about 9.7 s. The mechanism states 0x01–0x10 are the column states (16 per cycle, 10 cycles per band); 0x12 starts a band and 0x13 moves to the next one.
- On-time per burst at exposure 0x40, middle of a full camera picture (emulator, head-temperature reading ≤ 0x60). Furrtek's scope trace is the only real-printer measurement of a picture with all three grey levels; it checks the head-energy model at a second temperature reading, with no fitting (the owner's banner captures below needed the reading set to 0x90):

  | Level | Emulator | Real printer (Furrtek's scope) |
  |---|---|---|
  | Black | 1.55 ms | 1.56 ms |
  | Dark grey | 1.20 ms | 1.20 ms |
  | Light grey | 0.86–0.95 ms | 0.96 ms |

  With a reading of 0x80 the emulator gives 1.81 / 1.38 / 1.03 ms.
- **One head line on the owner's printer** (`hardware_tests/results/strobes.md`, 2026-12-18): the logic analyser on the first (upper) dot line of the head, during 16 self-test banners at 7, 8 and 9 V. Every banner matches the banner's pixel row 15, so that line is strobe line P1.7, and the emulator's P1.7 for the same banner with a head-temperature reading of 0x90 gives the same on-time per dot: a median difference of 14–27 µs, real / emulator 0.990, 81–100 % of the 160 dots within 0.1 ms (the worst at 7 V, where the differences come in ± pairs of adjacent dots: the analyser's column cut, not the head). The supply voltage does not change the on-time. Median real on-time in the banner: white 0.28, light grey 1.51, dark grey 2.79, black 2.45 ms (a cold head and the first lines of a job, so longer than Furrtek's mid-picture figures; black is shortened by the dots before it).
- **Heat compensation:** the on-time is not constant. The first burst of a job is about twice as long (2.99 ms for black). The on-time then steps down every 16 bursts as the head warms (1.85, 1.84, 1.80, 1.76 … ms), rises slightly towards the end, and the last line is the shortest (1.46 ms for black). The step comes from the table read at AB45, indexed by the line counter 0x72.
- White dots get only very short pulses (0.02–0.15 ms).
### Head energy model (L6)

Each dot gets its own on-window inside the 33-tick burst. The window is computed per column (`Line_FirstColumn`, `Line_NextColumnA/B`, `Line_Column*`) in four stages:

1. **Pixels.** `Line_CopyColumnSource` copies the 32 bytes of the tile column being printed (2 stacked tiles, 16 rows, 2 bit-planes). `Line_ExtractColumn` takes pixel x (`TileColumnX`, 0–7) of each row and applies the palette, giving 16 dot values 0–3 (`ColumnPixels`).
2. **History.** `Line_ColumnHistory` keeps, per row, the previous dot and the current dot (`RowHistory` = prev × 16 + cur) and looks up an energy code in `Tab_EnergyByHistory` (0xCCB6):

   | Previous \ current | 0 | 1 | 2 | 3 |
   |---|---|---|---|---|
   | 0 | 0 | 0x3B | 0x52 | 0x6B |
   | 1 | 0 | 0x29 | 0x45 | 0x65 |
   | 2 | 0 | 0x25 | 0x36 | 0x60 |
   | 3 | 0 | 0x21 | 0x2B | 0x4A |

   A dot that was already hot gets less energy.
3. **Heat of each element.** `RowHeat` (16 words, 8.8 fixed point) models the temperature of each of the 16 head elements:
   - per column, a printed dot adds `Tab_HeatAddByCode[code]` (0xD176), or `Tab_HeatAddFreshByTemp` (0xD276) for the first printed dot of its row in the band when the previous dot was white;
   - a white dot changes it by `Tab_IdleCoolByTemp` (0xD076, usually a decrease);
   - with no job running, about once a second (every 100 ticks awake, or every 1.0 s idle tick) it is multiplied by `Tab_DecayByTemp[t]` / 256 (0xDA76); there is no decay during a job;
   - every band change subtracts `Tab_BandCoolByTemp[t]` (0xD876).

   All of these depend on the temperature reading (TH1).
4. **Code and window.** `Line_ColumnEnergy`: code = `HeatTime` + `Tab_HeatCorr<grey>[RowHeatInt]` (one 256-byte table per grey level, 0xD476–0xD776) + history code, clamped to 0–0x64. `Tab_DotTicks` (0xCCF6) turns the code into a first tick and a tick count. Higher codes start earlier and last longer, so every dot's window ends at about the same tick. Even white dots can get a short window from their correction table, which gives the 0.02–0.15 ms pulses seen on white.

The tick length itself (`TREG1A`, µs) = `Tab_TickCurves*[BandIndex][step]` − `Tab_TickTrimBySoak[HeatSoak]`:
- 9 bands × 25 steps, of which only steps 12–21 are read (one per 16 columns);
- a warm set (0xDB88) and a cold set (0xDC7B), the cold set used when every `RowHeat` is zero;
- the trim grows with the number of bands printed since the head was last cold (0–40).

**Battery under load:** once, during the power-on homing, TC1 reads the battery with the motor running and the head lines off (`JobFlags.BattSample` is set only by `Job_StartHoming`). Low battery is raised at ≤ 0x7E, or at ≤ 0x9C if the reading sagged 8 or more below the reading taken just before the motor started (`BattAtStart`).


---

## 9. Errors and timeouts

**Sync loss (bad sync byte).** If the first byte of a packet is not 0x88, the second is not 0x33, or flag `DA.4` is set, the receiver (B3BF):

1. posts an **Init request if the printer is not printing** ("not printing" is defined below), so line noise while idle wipes the buffer. The main loop runs it at once (`Main_Commands`, 8564), even during a paper feed (code-read, not run in the emulator);
2. replies **0xFF** to every following byte (the bad byte itself was already answered 0x00, since a reply is loaded one byte ahead);
3. if busy (`Status.6`, B3CB: printing or feeding), sets `DA.4`, so every later packet until busy clears is also treated as garbage;
4. stays in this loop until the TC4 inter-byte timeout fires (a gap on the line).

A bad second byte takes the same path (B3B3: `jrs T` after a `jr` is always taken, because every jump sets JF), so it also wipes a job loaded while idle. In the emulator, Init, data, the empty data packet, then `88 00`, a gap, and Print: the Print reply is 0x10 and nothing prints.

**Power-on lockout.** Flag `71.5` is set at boot and cleared by the mechanism state machine (B0E7, B31F). Until then, every 0x88 is answered with 0xFF and the packet is dropped (unless a paper jam is already flagged).

**Inter-byte timeout.** Section 3: aborts the packet, rolls back data, clears the reply queue.

**Idle reset.** When the 0x041C counter wraps (13 ticks of silence while not busy; the `inc` at 82E8), the main loop (from 82EB) clears:

- break flag, packet error, memory-full flag, "image data full";
- decoder state;
- "unprocessed data" (unless jammed);
- copy count, memory pointers and ring buffer.

This is effectively an Init: `Cmd_Init` (857B) clears exactly the same state. So a sender must not pause too long between the last data packet and Print. After a job ends, the status also falls back to 0x00 by itself.

**Init has no shelf life.** Init only clears state; it sets no "initialised" flag that a later packet checks. What expires is the job loaded after it, through the idle reset above. In the emulator:
- data sent 100 ms, 500 ms or 10 s after Init is accepted and prints;
- a job with no Init at all also prints;
- data, empty data packet, then a 100 ms pause before Print: prints;
- the same with a 140 ms pause: the Print reply is 0x10 (the end-of-data packet was wiped) and nothing prints.

Every received byte reloads the timer, so a Game Boy that keeps polling with status packets (0x0F) keeps a loaded job alive indefinitely.

**"Not printing" and the two idle states.** The receiver's test for "not printing" (sync loss B3BF, status poll B4E3, Print B749) is the flag `JobFlags.Printing` (0xE1 bit 1). `Job_StartPrint` sets it (8739) once the temperature check has passed, about 26 ms after the Print command; it is cleared (862F) at the end of each copy, when the mechanism is back at rest, and set again when the next copy starts about 123 ms later (`StartDelay`). So it covers the margins of a copy but not the short gap between two copies, during which busy stays set. A feed-only job (0 copies) and the front-button feed set `Feeding` instead, so for these tests they count as "not printing" although the printer is busy. Init is different: it tests the busy bit (`Status.6`, B4F3), so it is refused, with 0x08 set, during any job, feeds included. Seen from the link there are two idle states:

| | Cold boot idle | Print-finished idle |
|---|---|---|
| Starts | after the start-up homing, about 1.58 s after power-on in the emulator and about 1.75 s on the owner's printer (before that every packet is answered 0xFF) | when the last copy and its bottom margin are done |
| Status | 0x00 | 0x04 ("image data full" stays set) |
| Flag `AfterPrint` (0xE1 bit 0) | clear | set: the next data packet starts a new image by itself |
| Image memory | SRAM test pattern, pointers at 0 | the last image, pointers still on it |
| Head heat model (`RowHeat`, `HeatSoak`) | cold | warm: the next job starts with slightly shorter strobes (section 8; code-read); it decays with time |

Init, a bad sync byte and the silence reset clear the same pointers and flags (`Cmd_Init`, 857B; idle reset, 82E8), so after any of them the two states look the same from the link. None of them clears the image memory contents or the heat model.

**Is Init needed?** No, for a sender that starts from a clean state. Init only resets pointers and flags, and two other mechanisms do the same:
- after a finished print, the next data packet starts a new image by itself (`AfterPrint`);
- after 123–133 ms of silence, the idle reset clears the same state as Init.

Init (or a pause of more than about 130 ms) is needed only when a new job follows one that did not finish cleanly. All cases run in the emulator:

| Before the new job | Without Init, no pause | Fix |
|---|---|---|
| power-on, or a pause > 130 ms | the job prints | none needed |
| a finished print (status polls in between) | the job prints, a new image | none needed |
| data sent, no Print | the new data is appended: the old image prints first (2 + 2 bands of data → 4 bands printed), and memory can fill (9 bands) | Init or a pause |
| data and the empty data packet, no Print | the next data packet is refused: reply 0x18 (packet error, the end-of-data was already received) | Init or a pause |
| a Break during a Print job | data packets are refused (0x14) until the next Init or the idle reset (a Break while idle or during a feed-only job blocks nothing) | Init or a pause |
| a print that ended with "unprocessed data" set (after an Init refused during the job, or a paper jam) | the data packet is dropped with 0xFF replies (B548); its own payload then posts an Init (sync-loss mode while idle), so the next data packet is accepted | nothing needed: the refused packet clears it (or a status poll, Init or a pause before it); nothing after a jam (it lasts until power-off) |

Games send Init anyway, to start from a known state and to detect the printer. Any packet detects it, since every reply starts with `0x81`; a status packet (0x0F) is the usual choice. An emulator must still accept Init.

**Idle and serial watchdog.** The printer enters IDLE mode (1 s tick) 133 ms after the last byte when nothing is pending, and the front button or a serial byte wakes it (emulator). The firmware also re-arms SIO2 in 1-byte mode (`Main_Tick`, `JobFlags.SioRearm`) when no packet has been in progress at two checkpoints of a free 12-tick cycle in a row: about 123–246 ms with no packet in progress (the cycle is not restarted by received bytes). The firmware has no timed power-off: nothing changes in 4 minutes of idle in the emulator.

**Supply cut (P5.3).** P5.3 is cleared, and never set again, when low battery is detected, and in the idle state after 27 encoder pulses with no job (paper pulled by hand). On the schematic it drives the latch of the head supply, which also lights LED1, so this probably cuts the head supply until the printer is switched off (inferred: the emulator does not model the supply).

**Paper jam.** During printing or feeding, a timer (0xF3/0xF4, counting up until it wraps) runs while waiting for the mechanism; on expiry the motor stops, the jam abort described in section 6 happens, and the state machine returns to 0.

**Head temperature / battery.** Checked at boot (battery), before each job (both) and periodically (A409). Out-of-range temperature → 0x40 (sticky). Low battery during operation → 0x80 (sticky) and the print is aborted: the emulator shows 0x06 → 0x86 → 0x84. **At power-on**, a low battery, an out-of-range head temperature or a failed SRAM test stops the start-up homing from running, so the power-on lockout is never lifted: the printer then answers **0xFF** to every packet and never reports 0x80 or 0x40 (a paper-jam flag is the only error that bypasses the lockout, B396).

---

## 10. Built-in self-test

- **Trigger:** at power-on the boot code (809C) reads P2.0 twice; if it is low both times (front button held), it sets 0xF5 = 1 and calls DDAD. The start-up homing (state 0x11, B05F) clears 0xF5 at any encoder pulse where the button is released, so the button must be held **until the motor stops** (about 1.6 s after power-on in the emulator); releasing it earlier cancels the test.
- **Image:** DDAD copies the **640-byte image at 0xDDEE–0xE06D** (standard Game Boy 2bpp tiles, 20 × 2 tiles = 160 × 16 px) into SRAM, as if one data packet had been received (0x85 = 0x280). The test print uses an after-margin of 3 (AFB7, state 0x15).
- **Content:** a speckled border, a Mario head, a "Hello!" banner and a Game Boy (`printer_test_image.png`).
- **Memory test:** just before this, routine DD85 writes an incrementing pattern over all 0x1680 SRAM bytes and reads it back. Any mismatch sets "other error" (0x40).
- **Feed button:** when idle, pressing the button starts a paper feed (state 0x17, 86C9).

The 1,280-byte block at 0xA57E–0xAA7D is **not** an image: it is `Tab_SramLayout`, 640 words giving the SRAM offset of each byte of a band in packet order (section 7).

---

## 11. Emulator checklist (for a BGB print interceptor)

Essential:

1. Answer 0x00 to every byte except the two reply slots: `0x81`, then status.
2. Sync on `88 33`. On a bad first or second byte, answer 0xFF until a gap in the traffic; if not printing, also reset (Init).
3. Accumulate the checksum (modulo 0x10000) over command, compression, both length bytes and payload; read the length and the checksum low byte first.
4. Data: accept until the empty data packet (no Init is needed first: after power-on, the idle reset or a finished print the printer takes data at once, section 9); keep at most 9 × 640 bytes.
5. RLE-decode compressed packets; pad each compressed packet to a whole 640-byte slot; don't pad uncompressed packets.
6. Print: require the empty data packet and 4 argument bytes. Apply the palette (0x00 = 0xE4), margins (high nibble before, low nibble after) and the copy count (0 = feed only).
7. Status bits and their lifecycle from section 6, including 0x08 after data, 0x04 after the empty packet, 0x06 while "printing", 0x04 after.
8. Keep busy (0x02) set for a realistic time. The Game Boy Camera and other games poll status until busy clears, and some games time out if the printer is too fast or too slow.

Init is optional for a sender that starts clean or pauses more than about 130 ms between jobs (section 9, "Is Init needed?"); an emulator must still accept it.

For hardware-level accuracy:

- Report the checksum-error bit one packet late.
- Mask 0x04 in the reply to the empty data packet.
- Treat Break (0x08) as abort; a Break during a Print job blocks data until the next Init or the idle reset.
- Idle reset after a period of silence (13 main-loop ticks: 124–125 ms on the owner's printer, hardware tester test 16).
- Reject Init while busy, setting 0x08.

Rendering: decode the stored bytes as 2bpp tiles, 20 tiles per row, 640 bytes per 16-pixel band, in the order received. Use exposure only to vary darkness, if wanted (offsets −16…+1 from table 0xCFF6).

---

## 12. Confidence and open questions

**C** (code-traced, read directly from straight-line code, and reproduced in the emulator where section 14 says so):

- packet format, sync bytes, checksum, `0x81` + status reply;
- command dispatch and acceptance rules;
- status bit mapping;
- RLE format, 640-byte slots, 9-slot limit;
- palette remap and palette-0 special case;
- self-test image and trigger;
- confirmed on a real printer by the owner: only multiples of 640 bytes print correctly; other lengths print leftovers from memory (section 7);
- reproduced in the emulator: jobs without Init (section 9), the status sequence (section 6), the one-packet checksum lag, Init-on-garbage while idle, 0xFF sync-loss mode, Init while busy setting 0x08, Break, the 9-packet limit, the idle reset and inter-byte timeouts, copies, the power-on lockout and the self-test;
- confirmed on the owner's printer with the hardware tester (`hardware_tests/`, 2026-12-06): the one-packet checksum lag and the rollback of a bad data packet (tests 1–3); the status poll clearing 0x08 before its reply (4); Print without the empty data packet (5); data lengths 0x3FF / 0x400 (6); the 9-band limit (7); RLE and the overrun of a compressed packet by the next one (8, 15); sixteen `00` bytes after and during a job (9, 10); Break (11, 22, 25); unknown commands (12); the byte timeout between 4 and 7 ms of silence, consistent with 5.12 ms (13); the reply deadline at double speed (14); the idle reset at 124–125 ms (16); Init right after Print (18); palette and exposure (19, 20); the packet errors (21); a new image without Init, copies, feed only, Print while printing (23, 24);
- confirmed on real printers by the owner's logic-analyser captures (section 16): every reply byte of 19 real sessions replayed at real time, the idle reset (0x04 kept after 112 ms of silence, cleared after 136 ms), busy 26 ms after Print (not busy at 20.6 ms, busy at 28.6 ms), the length of a job in cam revolutions (bands + margin units), the one-packet checksum lag and the 0x04 cleared by a bad checksum (seen after a reception error), the `FF FF` to data after a job with "unprocessed data" set.
- the low-battery reporting delay (`D9.1`): 147 main ticks of idle mechanism after detection (code, 8391–839D), 1.24 s in the emulator (section 6);
- measured on the owner's printer with a logic analyser on the motor connector and one head line (`hardware_tests/results/mechanism.md`, `strobes.md`, 2026-12-18): one cam turn is 288 encoder pulses, the cam sensor is active for 15 of them, an encoder pulse takes 3.92 ms (median; 3.89–3.97 ms per job) at any supply from 6 to 9 V; from rest the cam sensor falls after about 6 pulses and rises again at pulse 279, and the motor stops 5 pulses after a rising edge, so the start-up homing is 284 pulses; with the button held the banner runs on from the homing in one job of 1,433–1,434 pulses (279 + 285 + 3 × 288 + 5); the probed head line is row 15 (P1.7), and its strobes match the emulator's to 14–27 µs (median per banner) at a head-temperature reading of 0x90; at 6 V the motor still turns (one 284-pulse turn per attempt) but the head never strobes and the 5 V rail dips, as the firmware's low-battery check would do (I).

**I** (to check on real hardware):

- the power-on time: the owner's printer starts its homing 0.61–0.73 s after it is switched on (median 0.64 s, from the dip of the 5 V rail, `hardware_tests/results/mechanism.md`), the emulator at 0.47 s; the difference is probably the reset circuit and the oscillator start-up, which the emulator does not model. The 284-pulse homing then ends about 1.75 s after power-on (0.64 s + 284 × 3.92 ms), when the first `81` should come (derived: the link was not captured together with a power-on; the emulator answers it as its motor stops). In the tester's five captures the first `81` came 1.30–1.36 s after a lone `EF` byte, so that byte would come about 0.4 s after the power-on rather than at it;

- the effect of P5.3 (cutting the head supply), from the schematic;
- the length of the reply path and of the strobe interrupt in microseconds (the Hamster Club effect, section 16.1): the code path and the interrupt mask are traced and the deadline is measured on a real printer; the emulator's microseconds are rough.

**?** (not resolved): nothing left; the cam sensor's active window, the last item, was measured on 2026-12-18 (above).

The signals themselves are confirmed by the schematic: INT3 = encoder from CN1 pin 3, INT4 = cam sensor on CN1 pin 5, P5.2 = motor drive.

---

## 13. Method and files

- `src/` + `Makefile`: the editable source tree; `make check` rebuilds the ROM (md5 checked). `tools/make_source.py` writes it from the listing.
- `tools/build_listing.py`: builds `TMP87C840_printer_rom.asm` from the symbol files in `symbols/` (names, RAM, flag bits, registers, data types), with checks, and reassembles the listing text with `tools/t870asm.py`; the result must give the ROM md5 again (`symbols/README.md`).
- `tools/t870.py`: a TLCS-870 disassembler written for this work, based on MAME's `tlcs870d.cpp` opcode map. Note: `T`/`F` jump conditions test the CPU's JF flag; they are not always/never. After `test`, `jr T` is taken when the bit is **0**. `test` is Toshiba's alias of `LD CF,src.b`: it also loads the bit into CF, which the code uses to copy bits (`test (DE).A` then `ld (HL).0,CF`).
- `tools/trace.py`: the first plain tracer, kept for reference (unnamed listing). The tracing rules live on in `tools/build_listing.py`: recursive descent from the 16 interrupt vectors, following calls, branches and the 33 `jp (PC+A)` jump tables (one 31-entry mechanism state table at 0xAB65, and 32 tables at 0xBED7–0xCA58 in the strobe-table writers). About 16 KB of the 24.7 KB used ROM is code; the rest is tables and the self-test image.
- `TMP87C840_printer_rom.asm`: the annotated listing generated from `symbols/` (named routines, states, tables, RAM, flag bits and registers, each tagged; 886 short branch targets keep automatic `Lxxxx` / `Jxxxx` labels).
- `tools/check_repo_consistency.py`: checks every number quoted in the docs, that the generated files are fresh, the links, and the builds (`--slow` also re-runs the emulator checks).
- `printer_test_image.png`: the self-test band rendered 4×.
- `emulator/`: the firmware emulator and the protocol checks of section 14.
- `sniffs/`: the replay of real Game Boy ↔ printer captures through the emulator, and the protocol variants of the games (section 15).
- `real_datalogs/`: the owner's logic-analyser captures of real games printing, decoded and replayed at real time (section 16).
- `hardware_tests/`: the Arduino tester that drives a real printer, its expected replies from the emulator, the captures, results and paper photos (sections 16 and 17); the captures of the mechanism and of one head line, with their analysis (sections 2, 8 and 12).

Key routines for anyone continuing: `Int_SIO2_Receiver` (B373) · `Rx_WaitByte` (B9B4) · `Int_TC4_ByteTimeout` (B99E) · `Main_Loop` (80D5) · `Main_Commands` (8564) · `Cmd_Print` (85AB) · `Data_Main` (A2ED) · `Rle_NextByte` (A4C0) · `Sram_Read` / `Sram_Write` (A48F / A4A4) · `Sub_CheckTempBattery` (A409) · `Int_INT3_Encoder` and `Mech_Dispatch` (AAED, AB62) · `Line_FirstColumn` and the `Line_Column*` chain (8808, BA51-BBED) · `Boot_SramTest` (DD85) · `SelfTest_Load` (DDAD).

---

## 14. Verification by running the firmware

`emulator/gbprinter_emu.py` runs this ROM on an emulated TMP87C840 (8 MHz) and drives the link like a Game Boy (`emulator/README.md` lists what is modelled and what is guessed). `emulator/claims.py` replays most of the cases below; all 27 checks give the result shown (`emulator/claims_output.txt`), and the strobe row comes from `emulator/strobe_check.py`. The rows on the ADC thresholds, a battery drop during a print, the front button, copies, margins, band length and the end of a job were run by hand in the emulator and have no committed script. Statuses are the bytes the Game Boy reads after `0x81`.

| Case | Observed |
|---|---|
| Init, data, data, empty data, Print, status after 5 ms, status after 100 ms | 00 00 08 08 08 04 06 |
| Busy after Print | set 26 ms after the command, cleared at the end of the job; afterwards 0x04 stays |
| Status packet with a bad checksum, then two good ones | 00 01 00 (bit 0x01 one packet late) |
| Print without the empty data packet / with 3 argument bytes | 18 (packet error), nothing printed |
| Second empty data packet | 14 (packet error + full) |
| Data with compression flag 2 | 10 |
| 1,024-byte data, uncompressed / compressed, then status | 10 10 / 00 00 |
| Two status polls after data | 00 00 (the poll clears 0x08) |
| One junk byte while idle, then data | 00 (the data had been wiped by an Init); without the junk byte: 08 |
| Bytes after a junk first byte, no gap | all FF; after a gap > 5.12 ms the next packet is answered normally |
| 0x88 then a bad second byte | 00 FF FF; a job loaded while idle is wiped (Print then answered 0x10) |
| Two jobs with no Init and no pause | both print (576 motor pulses and 1,280 bytes each) |
| Data without Print, then a job at once | 2,560 bytes printed (old data first) |
| End-of-data without Print, then data at once | 18 (packet error) |
| Longest gap inside a packet that is still accepted | 3.92 ms + 1.2 ms byte time = 5.12 ms |
| Silence after the empty data packet that wipes the job | 125 ms (in this run; 123–133 ms depending on the tick phase, section 3) |
| Init while printing: status, Init reply, status | 06 0E 0E (Init ignored, 0x08 set) |
| Break while printing: Break reply, status 50 ms later, data (still busy), then once idle: data, Init, data | 02 06 04 14 04 00. Break takes effect at the next paper-feed phase: sent 0.1–0.6 s after this Print (top margin 1, during the margin feed), it stops the job 0.19–0.34 s later; in the middle of a band the band is finished first |
| 10 data packets | 00 then 08 × 9; 0x1680 bytes stored |
| Unknown command 0x03 with payload | 81 00 |
| Print with 0 sheets and margin 3 | busy (paper feed only) |
| Battery or head temperature out of range at power-on | FF to every packet (power-on lockout never lifted) |
| Battery dropping during a print | 06 → 86 → 84 (print aborted) |
| ADC channel 0 set before Print: 0x34 / 0x35 / 0xD7 / 0xD8 | 44 / prints / prints / 44: other error outside 0x35–0xD7, job refused; set during a print: 06 → 46 → 44 (aborted) |
| ADC channel 1 set before Print: 0x7F / 0x7E | prints / 04 → 84: low battery at 0x7E or below, job not started |
| Encoder stops during a print: status, Init, status | 28 28 28 (jam + unprocessed, sticky) |
| Front button held until the homing ends | self-test band printed (status 02 then 00); released earlier: no self-test |
| Copies | 2 sheets take exactly twice the motor pulses of 1 |
| Margins | each margin unit (either nibble) = one cam revolution of paper feed, about 1.1 s (section 15) |
| Band length | 288 encoder pulses (13 band start + 160 columns + 115 paper advance), about 1.13 s; not tied to the cam |
| End of a job | the motor runs on to the cam's home position, so a job lasts a whole number of cam revolutions |
| Strobe timing, exposure 0x40 | 160 bursts per band, one encoder pulse (3.92 ms) apart; on-time black 1.55, dark 1.20, light 0.86–0.95 ms in mid-picture (real printer: 1.56 / 1.20 / 0.96 ms); first line about 2× longer (section 8) |

The power-on sequence in the emulator:
1. RAM and SRAM test.
2. Homing at about 0.47 s in the emulator, 0.61–0.73 s on the owner's printer (measured from the dip of the 5 V rail at power-on): the motor runs one cam turn and stops a few pulses after the cam sensor's next rising edge: 283 pulses, 1.11 s (the owner's printer: 284 pulses, 5 after the edge, `hardware_tests/results/mechanism.md`).
3. Idle at about 1.58 s in the emulator, about 1.75 s on the owner's printer (derived from the homing).

Packets sent before step 3 are answered 0xFF.

---

## 15. Checked against real captures

The [Game Boy Printer sniffer](https://github.com/mofosyne/GameboyPrinterSniffer) holds 22 Arduino captures of Game Boys printing, from 19 games (several recorded by the owner), each packet with the printer's reply. In 21 of them the other end is a real printer; in one (`Game Boy Camera on BitBoy`) it is a BitBoy, a device that stands in for the printer, so its replies are not evidence for the printer. `sniffs/` replays the captures through the firmware in the emulator (method: `sniffs/README.md`; results: `sniffs/replay_results.md`; the protocol variants of each game: `sniffs/variants.md`).

**Framing.** All 5,265 packets of the 22 captures start `88 33`, carry their length low byte first (matching the payload), and have a checksum equal to the sum of the command, compression, length and payload bytes modulo 0x10000. Every reply starts `0x81`, except two `FF FF` and three broken `0x81` (below). This holds for every game and both link rates.

**Replies.** The 21 captures with a real printer hold 5,222 packets; replayed through the firmware, 5,219 replies are identical to the real printer's. The other 3 read `40 83`, which is `81 06` shifted by one bit, always while the printer prints: an error of the printer's own serial output, which the logic-analyser captures show too (the Hamster Club effect, section 16.1). (The BitBoy's 43 replies also match.) The captures have no timestamps, so the replay adjusts time only, and logs each adjustment (`sniffs/README.md`). What the real printer confirms:
- the status sequence of section 6: 0x08 from the second data packet on, 0x04 hidden in the replies to the empty data packet and to Print, busy appearing only after Print (Roadsters Trophy sends two polls right after Print and gets 0x04, 0x04, then 0x06);
- the idle reset: in 22 places the real printer dropped 0x04 with no Init. In the firmware only the idle reset does that, after 123 to 133 ms of silence in the emulator (13 ticks of 10.24 ms, measured in 1 ms steps), so the game was silent at least that long there;
- Init during a print refused with 0x08 set (Asteroids: status 0x0E), data during a print ignored, and the first data packet after that job abandoned with `FF FF` (Asteroids, twice: section 5);
- an empty data packet before any Init (Pokémon Trading Card Game), compressed packets of any length (Pokémon Trading Card Game, Tales of Phantasia), Break (Tsuri Sensei 2).

**Variants used by the games** (`sniffs/variants.md`):
- **Link rate:** Normal (8,192 Hz, about 1 ms per byte) or Double (16,384 Hz, Game Boy Color double-speed mode, 0.5 ms per byte), from the owner's table of printer games; the Double captures are replayed at 0.5 ms per byte.
- **Waiting for the print:** most games send status packets while the printer is busy; five send nothing until the print is over (Alice in Wonderland, Tarzan, Hello Kitty no Magical Museum, McDonald's Monogatari, and the last print of Pokémon Trading Card Game). Some games send a status poll between the empty data packet and Print. How often the other games poll, and whether they pause within a print, cannot be told from the captures: only the order of the packets is known.
- **Print arguments:** always 1 copy; margins 0x00, 0x03, 0x04, 0x10, 0x11, 0x13; palettes 0xE4, 0x00 (same as 0xE4), 0xD2, 0x47, 0xE1, 0x27, and the two-colour 0x03, 0x30, 0x07; exposures 0x1A–0x7F, and 0x80 (Asteroids, Mary-Kate & Ashley, Zelda), which the firmware replaces by 0x40.
- **Data:** 640-byte uncompressed packets, except in the two compressed games (variable lengths).

**Timing.** Only the Game Boy Camera's timing is known, because its code is disassembled (camera disassembly docs §17.10, measured on the Hello Kitty Pocket Camera, whose printer code is the Japanese Camera's): a byte takes 0.98 ms on the link and starts up to 1.34 ms after the previous one; between two status polls the Camera is silent for 90.2 ms; its longest silence before Print is 90.2 ms, well inside the 123–133 ms idle reset. The owner's real-time capture of a Game Boy Camera (section 16; camera disassembly docs §17.11) gives the real poll period: while printing, one status poll every 100.5 ms (median of 876 busy polls in `real_datalogs/decoded/Game_Boy_Camera_print_sessions_packets.csv`: an 11.35 ms packet and 89.1 ms of silence). The six Camera prints of the captures with a real printer (two Game Boy Camera captures and the Hello Kitty Pocket Camera: 9, 3, 7, 5, 9 and 1 bands, various margins) check the mechanism: the emulator uses the measured **288 pulses** per cam turn and 3.92 ms per pulse (section 12), and its busy time for each print (`sniffs/replay_results.md`) divided by the real number of busy polls gives 102–105 ms per poll, 1–5 % more than the Camera's 100.5 ms: no more than the cam revolution varies between the sessions of section 16 (1.087–1.144 s), so these printers turned a little slower than the owner's, or the sniffer missed a few polls (I). A margin unit and a band take 1.13 s each on the owner's printer, the "about one second per packet, a feed counting as one packet" of the owner's real printer. `sniffs/cam_period_fit.py` prints the six busy times for any cam turn (276–292 pulses: about 0.2 s more or less on the longest print per 4 pulses).

---

## 16. Checked against real-time captures (logic analyser)

The owner recorded the link cable of 19 print sessions, 18 games plus the Game Boy Camera, with a logic analyser at 24 MHz (`real_datalogs/`, 2026-12-04/05): every bit of both directions is timed. Decoded 19 sessions: 565,425 bytes, 14,947 packets, every checksum good, no byte outside a packet. The method is in `real_datalogs/README.md` and every figure below comes from `real_datalogs/decoded/report.md`.

**Replay at real time.** Each session was replayed through the firmware in the emulator with every Game Boy byte at its real time, and every byte the printer sent was compared, not only the replies: 564,397 of 565,425 bytes identical (99.82 %). The 343 packets with a difference all fall into the classes below; none shows a rule of the firmware that the real printer does not follow.
- **The Hamster Club effect: the printer's serial port while it prints at double speed** (199 packets; then 1 reception error and the 115 packets after it). At 16,384 Hz and only while printing, the reply byte `0x81` sometimes comes out as `01`, `40` or `C0` (the following status shifted by one bit, `83`), and a few stray bytes appear where the firmware sends 0x00. Once the printer also received a status packet corrupted. It then applied two rules of this document on real hardware: the checksum-error bit 0x01 in the next reply (one packet late, section 4), then 0x04 gone for the rest of the job (a bad checksum on a non-print packet clears it, section 4). The bytes the Game Boy sent were correct (good checksums on the analyser), so the error is inside the printer. Counted over all sessions: 154 broken `0x81` and 56 stray bytes in 3,997 packets at double speed while printing; none and 1 in 6,499 packets at normal speed while printing; 5 stray bytes in 4,447 packets while idle. This is **the Hamster Club effect**, explained in section 16.1.
- **The end of a job** (23 packets): one side still busy for one packet. Real jobs of the same kind jitter by about ±40 ms (below), and Asteroids sees the end only through 0.4 s data packets (it sends data instead of status polls while the printer is busy).
- **The idle reset by a few milliseconds** (2 packets): a game that waits a fixed 9.11 s after Print (Nakayoshi Cooking 5), with its job ending close enough to that wait that the reset falls on the other side.
- **The first packet of a capture** (3): the printer's state before the recording began.

**Timing rules confirmed on the real printers.**
- *Byte timeout:* the longest gap between two bytes inside a packet, over every session, is 2.32 ms, well below the 5.12 ms after which the firmware drops the packet.
- *Idle reset:* "image data full" (0x04) survived every silence up to 112.1 ms between two status polls (2351 cases) and was cleared after every silence from 135.9 ms (8 cases), around the firmware's 123–133 ms (section 3).
- *Busy after Print:* replies built up to 20.6 ms after the Print packet are not busy, from 28.6 ms they are; the firmware sets busy 26 ms after Print (section 6).
- *Length of a job:* 114 of the 152 jobs have an end bracketed by two status polls at most 150 ms apart (games that poll the busy bit). Each lasts a fixed delay plus (bands + margin units) cam revolutions: fixed delay 0.039 s, revolution 1.087 to 1.144 s depending on the session, residuals 28 ms RMS, 72 ms at most. The revolution time differs between sessions, not within one. It is not the batteries: the motor runs from the 5 V rail (section 2), and the owner's printer turns at the same speed from 6 to 9 V (3.89–3.97 ms per encoder pulse); a different printer or the state of its mechanism is more likely (I).
- *The cam in encoder pulses:* the logs time the revolution but not the number of encoder pulses in it. The firmware does: a band is a fixed 288 pulses (13 + 160 + 115) and only the last band of a job runs on to the cam's home position, so a job of b bands takes (b − 1) × 288 + 173 pulses rounded up to whole revolutions. The owner's printer, measured on its motor connector, turns the cam once every 288 pulses (`hardware_tests/results/mechanism.md`), so a job of b bands and m margin units takes b + m revolutions, as the real jobs do. At 288 pulses the sessions' revolutions give 3.78–3.97 ms per encoder pulse (`real_datalogs/decoded/mech_fit.csv`); the emulator uses the owner's 3.92 ms and the replays use each session's own period.
- *Games that wait instead of polling* wait a fixed time after Print, longer than the job: McDonald's Monogatari 7.07 s, Nakayoshi Cooking 5 9.11 s, Hello Kitty no Magical Museum 12.21 s after its 10-revolution jobs (about 1.1 s more than needed).


### 16.1 The Hamster Club effect

**Definition.** **The Hamster Club effect** (named by the owner, 2026-12-06, after the game that shows it most; its four prints are in `real_datalogs/README.md`, with those of the other captured games): while the printer prints, its strobe interrupt can delay the moment the firmware loads its reply into the serial port, and a Game Boy that starts reading the reply less than about 130 µs after the checksum byte then reads it one bit late or with its first bit lost (`01`, `40` or `C0` instead of `81`). The same lateness leaves stray bytes inside packets and, now and then, makes the printer read a received byte wrong (a checksum error on a good packet). It never happens while the printer is idle, nor at normal speed in any capture.

1. **How the reply is sent.** The Game Boy drives the clock; the printer can only shift out what is already loaded in its serial port. After the last byte of a packet (the checksum's high byte) the Game Boy clocks two more bytes, and the printer must have loaded its reply, `0x81` and the status, before their clock edges arrive.
2. **How long the printer takes (C, code).** The serial interrupt fires on the last clock edge of the checksum byte. The status byte is already built (after the checksum's low byte, B62F–B646); the SIO2 handler now bit-reverses the high byte, compares the checksum (B67C), sets or clears the error bits 0x01 / 0x04, and only then stops the serial port, loads `0x81` and the status into its 2-byte buffer and restarts it (`Rx_Reply`, SIO2CR1 = 0x67, then 0xA7): about 70 µs in the emulator, whose cycle counts are rough (I); under 85 µs on the owner's printer when nothing interrupts it (point 4).
3. **What delays it (C, code).** While that handler runs, every interrupt is masked except the strobe timer TC1, which times the heating pulses of the print head (`Int_SIO2_Receiver` sets EIR to 0x0011): the firmware puts print quality first. TC1 runs only while the printer prints. In the emulator a strobe lands in that stretch in 10–25 % of the polls made while printing and delays the restart by about 16 µs, two strobes by about 30 µs (I).
4. **When the Game Boy reads (C, analyser).** The Game Boy reads the first bit of `0x81` on the first rising clock edge of the reply byte, its first sampling edge, and the time from the last rising edge of the checksum byte to that edge decides. Measured on the games of this section and with the Arduino tester of `hardware_tests/`, which polls a real printer at 0 to 90 µs of extra silence, with bits of 80.7 µs (about 12.4 kHz, between the two Game Boy rates; `hardware_tests/results/Printer_tester_1.md`):

   | Who reads the reply (while printing; the games at double speed, the tester at 12.4 kHz) | First sampling edge of the reply | Polls | Broken `0x81` |
   |---|---|---|---|
   | Arduino tester, no extra silence | 85.3 µs | 539 | 101 |
   | Hamster Club | 91.6 µs | 1,278 | 146 |
   | Arduino tester, 15 µs more | 99.3 µs | 198 | 4 |
   | Arduino tester, 30 µs more | 114.3 µs | 198 | 2 |
   | Super Mario Bros. Deluxe, Link's Awakening DX, Densha de Go! 2, Asteroids | 122.1 µs | 2,290 | 8 |
   | Arduino tester, 45 to 90 µs more | 129.3 µs and later | 588 | 0 |
   | Love Hina Pocket | 366.3 µs | 429 | 0 |

   While idle no reply broke, even at 85.3 µs (255 tester polls in that run, and none in the tester's four later runs; and no broken `0x81` in the 785 game packets at double speed while idle). So on the real printer the reply is ready before an edge 85 µs after the checksum byte when nothing interrupts the handler, and the strobe interrupt pushes it past edges up to about 120 µs, more often the earlier the edge. Hamster Club reads at 91.6 µs, inside that window; the other games at 122.1 µs, at its very end; Love Hina long after it.
5. **What the Game Boy receives (C, analyser; which edge gives which error: I).** Every error is the printer's reply armed after the Game Boy has started clocking it: `01 06` is `81 06` with only its first bit lost (the reply loaded just after the first bit went out), `40 83` and `C0 83` are both reply bytes one bit late (loaded after the first sampling edge). The broken replies read `01 06` (126), `40 83` (18), `C0 83` (7), `01 02` (2), `01 03` (1).
6. **The same lateness on the receiving side (C, analyser).** Every stray byte is the Game Boy byte before it shifted right by one bit: the handler had not yet cleared the receive buffer when the next byte started (`44` after `88`). Most are harmless; once in a while the handler is late enough to read the received byte wrong, which gives a checksum error on a packet the Game Boy sent correctly, reported in the next reply (one packet late, section 4) and, the packet not being a Print, with 0x04 cleared. Hamster Club's one reception error is such a packet: a stray `07` (its command byte, read late), a bad checksum reported in the next reply (`01 03`, 0x04 gone). The tester's captures hold three (a `01` reply after a packet with a good checksum on the analyser): in test 14, a stray `19` right after the second sync byte of a poll at 133.520 s (that byte read late; the next packet got `81 01`), and a stray `07` right after the checksum's low byte at 164.633 s (then 0x04 gone); in test 20 (`Printer_tester_3`), a stray `07` right after the command byte at 65.144 s, as in Hamster Club (`81 03`, then 0x04 gone, so that job ended `81 00`).
7. **What it does and does not do.** The print itself is never damaged, and after a broken reply the printer goes on normally with the next packet (C, analyser); a game that sees a bad reply just polls again (Hamster Club then waits 112 ms instead of 28 ms). The Hamster Club effect is a timing margin of the printer that the fastest pollers use up, not a fault of either device: a game that reads the reply less than about 130 µs after the checksum byte will see it while the printer prints (at normal speed the first sampling edge comes at least 122 µs plus a whole bit after it). A game avoids it by leaving that much time before the reply, or by tolerating a bad reply and asking again. An emulator does not need to reproduce this.

---

## 17. Pan Docs against the firmware

The community reference for the printer is the [Game Boy Printer page of Pan Docs](https://gbdev.io/pandocs/Gameboy_Printer.html) (gbdev), read here from its source (github.com/gbdev/pandocs, commit `190746a`, 2026-12-03). Every statement of that page was compared with this document. Where the two differ, the firmware is the reference (owner, 2026-12-06): the right column says what the printer really does. Evidence: the code (C), the emulator running this ROM (`emulator/pandocs_check.py`, output in `emulator/pandocs_output.txt`), the real printers in the owner's logic-analyser captures (section 16; counts from `real_datalogs/decoded/report.md`, every reply that starts `0x81`), and a real printer driven by the Arduino tester of `hardware_tests/` (`hardware_tests/results/Printer_tester_1.md` to `Printer_tester_5.md`; every reply matched the emulator's, apart from the broken replies and reception errors of the Hamster Club effect (section 16.1), a job end one poll apart, and a few `FF` replies read as `80`).

### 17.1 Discrepancies

| # | Pan Docs says | The firmware does | Evidence |
|---|---|---|---|
| 1 | "8 KiB of RAM … allow a maximum bitmap area of 160\*200 pixels between prints" | The image memory is 9 slots of 640 bytes, 0x1680 bytes = 9 bands = **160 × 144** pixels (20 × 18 tiles, as Pan Docs itself says under command 4). The SRAM chip holds 8 KB, but only 0x1680 bytes are used; a tenth band is acknowledged and not stored (emulator: ten 640-byte packets, 5,760 bytes stored) On a real printer, ten bands sent (nine light grey, the tenth black) printed nine light grey bands | code (A36F, section 7), emulator, real printer (tester test 7) |
| 2 | Detection: "Send these 9 bytes", followed by eight | A slip: the status packet is 8 bytes (`88 33 0F 00 00 00 0F 00`), then the two reply slots. Also: until the start-up homing ends (about 1.58 s after power-on in the emulator) every packet is answered `FF FF` (emulator, 0.5 s after power-on: `FF FF`), and forever if the battery or the head temperature is out of range at power-on (section 9) | code (B399), emulator |
| 3 | Command 1 "clears the printer's buffer RAM" | Init resets pointers and flags only (`Cmd_Init`, 857B). The image memory itself is never cleared, so a band that is not filled to 640 bytes prints what the memory held before (section 7; confirmed on a real printer by the owner) | code, emulator, real printer |
| 4 | Command 1: "The normal status replied should be $00" | The reply is the status from **before** the Init runs: `00` from a clean state, `04` after a finished job, `0E` while printing (Init refused, 0x08 set; section 5). Emulator after a job: status `04`, Init `04`, then status `00`. Real replies to Init: `00` x105, `04` x37, `0E` x2 | code, emulator, real printers (also tester test 3) |
| 5 | Command 4: "Data length: max. $280" | A data packet may hold up to 0x3FF bytes (length ≥ 0x400: packet error, or dropped silently if compressed). A longer packet runs on into the next slot (emulator: one packet of 0x3FF bytes, 1,023 bytes stored). 0x280 is the size that prints cleanly (only whole 640-byte bands print without leftovers, section 7), not a limit | code (B510), emulator, real printer (tester test 6) |
| 6 | "An empty data packet must be sent before sending command 2 … otherwise the print command will be ignored" | True, and the Print packet's own reply shows packet error 0x10 (emulator: Print reply `18`) | code (B74F), emulator, real printer (tester test 5) |
| 7 | Command $F: "a 'nop' command used only to read the Status byte" | Not a no-op. While not printing and not jammed it clears "unprocessed data" (0x08) **before** its own reply is built, and it lifts the mask that hides 0x04 in the replies after the empty data packet (`Rx_CheckCommand`, B4E3; section 6) | code, real printers (rows 8–9; tester test 4) |
| 8 | Example: after the data, "Ask for status with command $F, the answer should now be $81, $08" | `81 00`: the poll clears 0x08 before replying (row 7). 0x08 shows only in the reply to the next data or empty data packet. Real replies to a status poll right after a data packet: `00` x224 | code, real printers |
| 9 | Example: the empty data packet and the Print command answer "still $81, $08" | Only when the empty data packet comes right after a data packet. Real replies: empty data after data `08` x108; empty data after a status poll or Init `00` x44; Print after the empty data packet `08` x99, `00` x23; Print after a status poll `04` x30 (the poll lifted the mask on 0x04) | code, real printers |
| 10 | Commands: 1, 2, 4 and $F | Also 0x08 **Break** (stops a Print job; a Break during a Print job also refuses data until the next Init or the idle reset, section 5). Any other command is checksummed and answered normally, and does nothing (section 5) On a real printer a Break 1 s after a 9-band Print stopped the job before any band was printed | code, real printer (tester tests 11, 12, 22 and 25) |
| 11 | Status bit 0: "Set when the calculated checksum doesn't match the received one" | Set at the compare, but the reply of that packet was already built (status copied at B646, compare at B67C, reply written from that copy at B691), so the Game Boy sees 0x01 in the reply to the **next** packet (section 4). The checksum still protects the job: a packet with a bad checksum is not executed (its command is not posted, its data are rolled back; `Rx_PostCommand`, B6C9, section 7); only the report is one packet late, and it stays set until a packet with a good checksum. Confirmed on a real printer with the tester: a status packet with a bad checksum, then two good ones, replied `00`, `01`, `00` (test 1); a data packet with a bad checksum `00`, the next data packet `01` (test 2); a Print with a bad checksum `08`, the next poll `05` (test 3) | code, emulator, real printer (tester tests 1–3) |
| 12 | Status bit 1, currently printing: "Set as long as the printer's burnin' paper" | Busy covers the whole job, margins and copies included, and the paper feeds that burn nothing (a Print with 0 sheets, the front button). It comes up 26 ms after the Print packet, so the first poll may not show it (section 6; on the real printers: not busy up to 20.6 ms, busy from 28.6 ms) | code, emulator, real printers |
| 13 | Status bit 2, "Image data full" (no description) | Set by the empty data packet (end of data), **not** when the memory is full: a tenth band is dropped without any flag (row 1). Cleared by Init, the idle reset and a bad checksum on a packet other than Print or Break | code, emulator |
| 14 | Status bit 5, paper jam: "Set when the encoder gives no pulses when the motor is powered" | That is one of two watchdogs: no encoder pulse for 12 main-loop ticks (about 123 ms), or the cam sensor not changing within 104 encoder pulses while active and 408 while inactive (`Main_CamWatchdog`). Paper jam, other error and low battery stay set until power-off | code |
| 15 | "Optionally send 16 zero bytes to clear the printer's receive buffer (GB Camera does it)" | The printer has no such buffer: after each packet it is waiting for `88`. A `00` instead is a bad sync byte (section 9). While idle it posts an **Init** (after a job the status falls from `04` to `00`) and the printer answers `FF` until the line has been quiet for 5.12 ms (emulator: status `04`, sixteen `00`, status `00`; the same on a real printer, which answered the sixteen `00` with `00` then fifteen `FF`). While printing, every later packet is answered `FF FF` until the job ends, which hides the busy bit from the polls (emulator: `FF FF` to every poll until the job ended, then `04`; the same on a real printer). The Game Boy Camera does not send them: no byte outside a packet in the owner's capture of its print sessions (section 16), nor in its ROM (Game Boy Camera disassembly, docs §21.3) | code, emulator, real printers (tester tests 9 and 10) |
| 16 | "The printer has a timeout of 100ms for packets. If no packet is received within that time, the printer will return to an initialized state (meaning the link and graphics buffers are reset)" | 13 main-loop ticks of 10.24 ms without a byte, **123–133 ms**, and only while not printing (any byte counts, so a polling Game Boy never triggers it). It resets the same pointers and flags as Init; the image memory is not cleared (section 9). Real printers: 0x04 kept after silences up to 112.1 ms, cleared from 135.9 ms (section 16); the hardware tester's sweep in 1 ms steps: kept up to 124.0 ms, cleared from 125.0 ms (test 16; where it falls in 123–133 ms depends on the phase of the 10.24 ms tick) | code, emulator, real printers |
| 17 | "There appears to be an undocumented timeout for the bytes of a packet" | 5.12 ms from the end of one byte to the end of the next (timer TC4, 20 × 256 µs), so slightly less of silence. Then the packet is dropped, data rolled back, and the next byte must be a new `88` (section 3) | code, emulator; real printer: a 4 ms pause accepted, 7 ms refused (tester test 13) |
| 18 | Compression: "Some sort of RLE?" | Control byte c < 0x80: copy the next c + 1 bytes; c ≥ 0x80: repeat the next byte (c & 0x7F) + 2 times. Each compressed packet is padded with zeros to whole 640-byte slots, and a run that crosses a slot boundary is cut short. Not in Pan Docs either: the runs are expanded after the packet, and a data packet that follows too soon (27 ms was too soon on a real printer, 107 ms enough) overwrites the runs not yet read and is itself read as RLE until the slot is full (section 7; on paper, a band black for 24 or 32 tiles, then white) | code, emulator, real printer (tester tests 8 and 15) |

### 17.2 Agreement

- The packet format: `88 33`, command, compression flag 0/1 (> 1 is a packet error), length and checksum low byte first, the checksum summing everything but the sync bytes (16-bit), the printer answering `00` during the packet and `81` + status in the two slots after it (whatever the Game Boy sends there).
- The status bit positions and names (0x01 … 0x80) and "a non-zero high nibble is an error".
- The Print arguments: sheets 0–255 with 0 = feed only, margins as two nibbles (before, after), palette (0xE4 typical; 0x00 also means no remapping), a 7-bit exposure (values above 0x7F become 0x40). On a real printer (hardware tester tests 19 and 20): palette 0x00 printed like 0xE4, 0x1B printed the four grey levels in reverse, and exposure 0x80 printed like 0x40.
- Exposure "−25 % darkness for $00 and +25 % for $7F" (the official manual): the emulator gives a strobe on-time 14 to 30 % shorter at 0x00 and 10 to 30 % longer at 0x7F than at 0x40, depending on the grey level and the head temperature. On-time is not darkness, so this is a consistency check only. On paper (tester test 20) 0x00 printed lighter (the light grey nearly gone) and 0x7F darker than 0x40.
- The empty data packet before Print; 20 × 18 tiles at most; tiles in tilemap order, 16 bytes each; larger pictures in several jobs with no margins (not checked on paper).
- The typical status sequence `00` → `08` → `06` → `04` when data, empty data and Print follow each other directly, with status polls only after the Print (rows 8–9 for the other orders).
