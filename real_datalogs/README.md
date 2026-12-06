# Real-time captures of real Game Boys printing on a real printer

The owner's logic-analyser recordings (Saleae Logic, 24 MHz, 2026-12-04/05) of the link cable between a Game Boy and a Game Boy Printer, one `.sal` file per game: SOUT (channel 0, Game Boy → printer), SIN (1, printer → Game Boy), CLOCK (2). Unlike the Arduino captures of `sniffs/`, every bit is timed, so the firmware can be replayed at the real time of every byte, and every timing rule of the firmware can be checked on the real printers.

| File | What it is |
|---|---|
| `*.sal` | The captures (19 sessions, 18 games plus the Game Boy Camera's own print session) |
| `decoded/*_packets.csv` | One row per packet: start time, command, compression, length, checksum, the printer's two replies, duration, the longest gap between two bytes, the silence before it, the PRINT arguments |
| `decoded/summary.csv` | One row per session: bytes, packets, good checksums, bit period (link rate), longest gap inside a packet, prints |
| `decoded/jobs.csv` | Every PRINT: copies, margins, bands, and the window in which the real job ended (the last reply with busy, the first without) |
| `decoded/mech_fit.csv` | The length of the real jobs fitted per session: revolution time and the encoder period it gives at 280 pulses per turn |
| `decoded/report.md` | What the captures show against the firmware; quoted in `Printer_protocol.md` section 16 |
| `decoded/reply_bytes.csv` | The first reply byte of every packet, over these captures and the hardware tester's (`hardware_tests/captures/`); quoted in section 3 |

| `images/` | Pictures rebuilt from the data a game sent (`tools/datalog_images.py`) |

The per-byte arrays (`*_bytes.npz`, 4 MB) and the replay results are not committed: they are regenerated from the `.sal` files.

## How

```
python3 tools/real_datalogs.py                       # decode every .sal into real_datalogs/decoded/
python3 tools/datalog_jobs.py real_datalogs/decoded real_datalogs/decoded/jobs.csv
python3 tools/datalog_mech_fit.py real_datalogs/decoded/jobs.csv real_datalogs/decoded/mech_fit.csv
python3 tools/datalog_replay_all.py real_datalogs/decoded real_datalogs/decoded/mech_fit.csv /tmp/replay    # about an hour, two at a time
python3 tools/datalog_report.py real_datalogs/decoded /tmp/replay real_datalogs/decoded/report.md
python3 tools/datalog_reply_bytes.py real_datalogs/decoded/reply_bytes.csv
```

- **Decoding** (`tools/real_datalogs.py`). `tools/sal_read.py` (copied from the Game Boy Camera disassembly, where the `.sal` format was reverse-engineered) gives the transitions of each channel. A bit is read on SOUT and SIN just before each rising clock edge; a run of rising edges with no gap longer than three bit periods is cut into bytes of 8 bits; packets start at `88 33`.
- **Replay** (`tools/replay_datalogs.py`). The emulated printer boots for 3 s (its power-on homing done); then every Game Boy byte of the session is clocked in at its real end time (start of the first bit + 8 bit periods), and the byte the printer shifts out at that moment is compared with the real SIN byte, for every byte, not only the two reply bytes. Nothing is steered: the timing is the capture's own. The paper motor's speed is set per session (the next point); a session with no polled job end keeps 4.00 ms per encoder pulse.
- **Length of a job** (`tools/datalog_jobs.py`, `tools/datalog_mech_fit.py`). The real end of a job is known only from games that poll the busy bit: it lies between the last reply that shows busy and the first that does not. Jobs whose two polls are at most 150 ms apart are fitted as a fixed delay plus (bands + margin units) cam revolutions, one fixed delay for all, one revolution time per session (the motor runs on the batteries).
- **Other checks** (`tools/datalog_idle_reset.py`, `tools/datalog_line_errors.py`): the silences that 0x04 survives or not between two status polls; the bytes on SIN that the firmware never sends (anything but 0x00 outside the two reply bytes, and a reply byte other than 0x81).

## Hamster Club's prints

The four pictures Hamster Club sent to the printer during its capture, the game that shows the Hamster Club effect most (`Printer_protocol.md` section 16), rebuilt from the data packets on the link (`python3 tools/datalog_images.py real_datalogs/decoded/Hamster_Club_bytes.npz real_datalogs/images`): each is 9 bands, 160 × 144 pixels, uncompressed, printed with palette 0xE4 and exposure 0x40. They are the data the game sent, drawn at twice the size, not a scan of the paper.

![Hamster Club print 1](images/Hamster_Club_print_1.png) ![Hamster Club print 2](images/Hamster_Club_print_2.png)
![Hamster Club print 3](images/Hamster_Club_print_3.png) ![Hamster Club print 4](images/Hamster_Club_print_4.png)
