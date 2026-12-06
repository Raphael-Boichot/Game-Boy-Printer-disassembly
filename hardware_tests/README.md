# Hardware tests

`printer_tester/printer_tester.ino` drives a real Game Boy Printer from an Arduino, standing in for the Game Boy. It is derived from the owner's standalone tester (The-Arduino-SD-Game-Boy-Printer, `Research/Game_Boy_Printer_standalone_tester`), with the same wiring and the same bit loop (`HALF_US` = 30 µs, which with the pin overhead gives 80.7 µs bits, about 12.4 kHz, on the analyser). Each test checks statements of `Printer_protocol.md` that come from the code and the emulator but have not been seen on a real printer. The replies, read from the logic-analyser capture, are compared with the replies the firmware gives in the emulator (`expected.txt`, written by `expected.py`).

| Test | What it checks | Where it is stated |
|---|---|---|
| 0 | Every packet answered `FF FF` until the start-up homing ends | section 9, section 17 row 2 |
| 1 | The checksum-error bit shows in the reply to the next packet | section 4, section 17 row 11 |
| 2 | A data packet with a bad checksum is rolled back (on paper: no black band) | sections 4 and 7 |
| 3 | A Print with a bad checksum does nothing; Init's reply after a job shows 0x04 | sections 4 and 5, section 17 row 4 |
| 4 | A status poll clears "unprocessed data" before its own reply | section 6, section 17 rows 7–9 |
| 5 | Print without the empty data packet: packet error, no print | section 17 row 6 |
| 6 | A data packet of 0x3FF bytes is accepted, 0x400 is a packet error | section 7, section 17 row 5 |
| 7 | Nine bands at most: the tenth (black) is acknowledged and not printed | section 7, section 17 rows 1 and 13 |
| 8 | Compression: `FE FF` repeated gives a black band | section 7, section 17 row 18 |
| 9 | Sixteen `00` bytes after a job: a bad sync byte, the printer posts an Init | section 9, section 17 row 15 |
| 10 | Sixteen `00` bytes while printing: polls answered `FF FF` until the job ends | section 9, section 17 row 15 |
| 11 | Break during a print | section 5, section 17 row 10 |
| 12 | Unknown commands are acknowledged and do nothing | section 5, section 17 row 10 |
| 13 | The 5.12 ms timeout between two bytes of a packet | section 3, section 17 row 17 |
| 14 | Reply timing while printing (the Hamster Club effect): broken replies against the silence before the first reply byte | section 16 |
| 15 | A compressed black band, then a light grey packet 5, 20 or 100 ms later: the expansion of a compressed run cut by the next packet (the sketch's 5, 20 and 100 ms come out as 12.2, 27.4 and 107.5 ms with its Serial output) | section 7 |
| 16 | The idle reset: 0x04 after a silence of 110 to 140 ms, in 1 ms steps | section 9, section 17 row 16 |
| 18 | Init right after Print (carried out, the print still runs) and 40 ms after it (refused) | section 5 |
| 19 | Palette: 0xE4, 0x00 (no remapping) and 0x1B (reversed) on a band of the four grey levels | section 17.2 |
| 20 | Exposure 0x00, 0x40, 0x7F and 0x80 on the same band | section 17.2 |
| 21 | Packet errors: a second empty packet, compression 2, data after the empty packet, Print with 3 arguments; a compressed packet of 0x400 bytes dropped without an error | section 5 |
| 22 | Break while idle, then data; a Break during a Print job, then data after 3 s of silence (the idle reset has lifted the block by then) | section 5 |
| 23 | Data after a finished print without Init: a new image | section 5 |
| 24 | Two copies without margins, a feed-only Print, a Print sent while printing | sections 5 and 8 |
| 25 | A Break while a band prints: data refused (packet error) until the idle reset or Init | section 5 |

`RUN_TESTS` at the top of the sketch chooses the tests and their order (test 0, which waits for the printer, first). Use: the tester runs on its own, so the computer's USB port stays free for the logic analyser. Wire it as the original tester (pin 2 CLOCK, pin 3 Arduino → printer, pin 4 printer → Arduino, GND) and power the Arduino from a USB charger, a power bank or a battery. Start the analyser (CLOCK, SOUT, SIN; optional fourth channel on pin 5, MARK: high during each test, with as many 1 ms pulses as the test number at its start), power the Arduino, then switch the printer on: test 0 polls until the printer answers, then the tests of `RUN_TESTS` run in order (all of them by default), 2 s apart, and the tester stops. There is no test 17. At the end the LED is steady if every compared reply matched the emulator, and blinks fast otherwise; the replies themselves are read from the capture. Tests 2, 3, 8, 9, 10, 18, 22, 23, 24 and 25 print one or two short jobs each, tests 15, 19 and 20 three or four, test 7 nine bands, test 11 a stopped job, and test 14 three 9-band jobs. A Serial log (115200 baud) is printed too, for when a computer is connected.

The bit timing is set by `HALF_US` (30 µs: 80.7 µs per bit with the Arduino's pin overhead, measured on every capture); the analyser gives the real timing. A byte's eight bits are sent with interrupts off. The expectations assume a byte every 0.6 ms, and their poll times count polls × 100 ms (the real poll period is about 112 ms) (`python3 expected.py [ROM] [tests] > expected.txt`, a few minutes).

## Results

The photos are the owner's, of the paper each run printed.

`python3 hardware_tests/analyse_tester.py hardware_tests/captures/NAME.sal hardware_tests/results/NAME.md` decodes a capture (the decoder of `real_datalogs/`), cuts it into the tests, lists each test's packets and replies beside the emulator's, and tabulates the reply timing.

| Capture | Result |
|---|---|
| `captures/Printer_tester_1.sal` (2026-12-06, the owner's printer, no MARK channel) | `results/Printer_tester_1.md`; paper of tests 7 to 10 and the start of test 14: [photo](results/Printer_tester_1_paper.jpg). Tests 1 to 13: every reply as in the emulator, apart from the broken replies of the Hamster Club effect (`Printer_protocol.md` section 16.1) while printing, the end of the jobs of tests 7 and 10 seen one poll earlier or later, and three `FF` replies read as `80` in test 10 (the same lateness, section 3). Test 14: the reply deadline measured on hardware (section 16). Test 0: the printer's power line was not probed, so the start-up time is not measured (a lone `EF` byte 1.30–1.36 s before the first `81` in every capture may mark the switch-on, `Printer_protocol.md` section 12). Paper, in order: one light grey band (test 2: the bad-checksum black band was rolled back), one (test 3), nine (test 7: the tenth band, black, not printed), a band black for its first 24 tiles and white for the rest, then a light grey band (test 8: the light grey packet, sent while the compressed runs were still being written out, overwrote the last two runs in the receive ring and was read as RLE until the slot was full, section 7; the emulator gives the same 24 tiles), one (test 9), one (test 10), nothing (test 11: the Break came before the first band), then nine, nine and nine (test 14). |
| `captures/Printer_tester_2.sal` (2026-12-06, test 15 only: `--tests 0,15`) | `results/Printer_tester_2.md`; [photo](results/Printer_tester_2_paper.jpg). The light grey packet 12.2, 27.4 and 107.5 ms after the compressed black band: on paper the band was black for 24 tiles, then 32 tiles, then whole, the rest white; the following light grey band ended with about 4 tiles, then 1 tile, of what the memory held before, then none (section 7). Every reply as in the emulator, apart from the broken replies of the Hamster Club effect (`Printer_protocol.md` section 16.1). |
| `captures/Printer_tester_3.sal` (2026-12-06, `--tests 0,16,18,19,20`) | `results/Printer_tester_3.md`; [photo](results/Printer_tester_3_paper.jpg). Test 16: 0x04 kept after silences up to 124.0 ms, cleared from 125.0 ms (the emulator in `expected.txt`: 129 / 130 ms, another phase of the 10.24 ms tick). Test 18: as in the emulator (Init 5.8 ms after the end of the Print packet: `00`, the band printed; 40.9 ms after: `0A`), two bands. Test 19: palettes 0xE4 and 0x00 printed white to black, 0x1B black to white. Test 20: exposure 0x00 lighter, 0x7F darker, 0x80 as 0x40. |
| `captures/Printer_tester_4.sal` (2026-12-06, `--tests 0,21,22,23,24`) | `results/Printer_tester_4.md`; [photo](results/Printer_tester_4_paper.jpg). Every reply as in the emulator, apart from the broken replies of the Hamster Club effect (`Printer_protocol.md` section 16.1). Test 21: the four packet errors (`10`, `18` for the Print) and the compressed 0x400 packet dropped silently (`00`). Test 22: data accepted 7 ms after a Break while idle; after a Break during the first feed of a Print job the data came 3 s later, after the idle reset, so this does not show whether that Break blocked data (the code says it does). Paper, in order: one black band (test 22: the stopped job printed nothing), one light grey then one black band (test 23: a new image without Init), two light grey bands with no gap (test 24: two copies), a blank feed, one light grey band (the second Print ignored, `02`). |
| `captures/Printer_tester_5.sal` (2026-12-06, `--tests 0,25`) | `results/Printer_tester_5.md`; [photo](results/Printer_tester_5_paper.jpg). Every reply as in the emulator, apart from six broken replies while printing: after a Break while a band printed, data got `81 14` (packet error) until 300 ms of silence, then `81 00`. Paper: two light grey bands with no gap (the first printed before the Break, 1.5 s after the Print at about 1.1 s per band, and the second, in progress at the Break, finished), then the black band; the third band was not printed. |
