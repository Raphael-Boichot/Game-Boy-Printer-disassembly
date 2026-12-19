# Real-time captures of real Game Boys printing on a real printer

The owner's logic-analyser recordings (Saleae Logic, 24 MHz, 2026-12-04/05) of the link cable between a Game Boy and a Game Boy Printer, one `.sal` file per game: SOUT (channel 0, Game Boy → printer), SIN (1, printer → Game Boy), CLOCK (2). Unlike the Arduino captures of `sniffs/`, every bit is timed, so the firmware can be replayed at the real time of every byte, and every timing rule of the firmware can be checked on the real printers.

| File | What it is |
|---|---|
| `*.sal` | The captures (19 sessions, 18 games plus the Game Boy Camera's own print session) |
| `decoded/*_packets.csv` | One row per packet: start time, command, compression, length, checksum, the printer's two replies, duration, the longest gap between two bytes, the silence before it, the PRINT arguments |
| `decoded/summary.csv` | One row per session: bytes, packets, good checksums, bit period (link rate), longest gap inside a packet, prints |
| `decoded/jobs.csv` | Every PRINT: copies, margins, bands, and the window in which the real job ended (the last reply with busy, the first without) |
| `decoded/mech_fit.csv` | The length of the real jobs fitted per session: revolution time and the encoder period it gives at 288 pulses per turn (the measured cam turn) |
| `decoded/report.md` | What the captures show against the firmware; quoted in `Printer_protocol.md` section 16 |
| `decoded/reply_bytes.csv` | The first reply byte of every packet, over these captures and the hardware tester's (`hardware_tests/captures/`); quoted in section 3 |

| `images/` | The pictures the games sent, rebuilt from the data packets (`tools/datalog_images.py`; the Game Boy Camera session left out) |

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
- **Replay** (`tools/replay_datalogs.py`). The emulated printer boots for 3 s (its power-on homing done); then every Game Boy byte of the session is clocked in at its real end time (start of the first bit + 8 bit periods), and the byte the printer shifts out at that moment is compared with the real SIN byte, for every byte, not only the two reply bytes. Nothing is steered: the timing is the capture's own. The paper motor's speed is set per session (the next point); a session with no polled job end keeps the emulator's 3.92 ms per encoder pulse.
- **Length of a job** (`tools/datalog_jobs.py`, `tools/datalog_mech_fit.py`). The real end of a job is known only from games that poll the busy bit: it lies between the last reply that shows busy and the first that does not. Jobs whose two polls are at most 150 ms apart are fitted as a fixed delay plus (bands + margin units) cam revolutions, one fixed delay for all, one revolution time per session (the speed differs between sessions; it does not follow the supply voltage, `hardware_tests/results/mechanism.md`).
- **Other checks** (`tools/datalog_idle_reset.py`, `tools/datalog_line_errors.py`): the silences that 0x04 survives or not between two status polls; the bytes on SIN that the firmware never sends (anything but 0x00 outside the two reply bytes, and a reply byte other than 0x81).

## The prints of the captured games

Every picture the games sent to the printer during their captures, rebuilt from the data packets on the link with `tools/datalog_images.py` (for each capture: `python3 tools/datalog_images.py real_datalogs/decoded/NAME_bytes.npz real_datalogs/images`). Each is drawn with its Print's palette, at twice the size; prints sent one after another with no margin between them come out of the printer as one continuous picture and are joined. They are the data the games sent, not scans of the paper. The Game Boy Camera session is left out: its pictures are the owner's own photos.

Hamster Club, the game that shows the Hamster Club effect most (`Printer_protocol.md` section 16.1), sent four pictures of 9 bands, uncompressed, with palette 0xE4 and exposure 0x40.

### 1942

![1942 1](images/1942_print_1.png)

### Alice in wonderlands

![Alice in wonderlands 1](images/Alice_in_wonderlands_print_1.png)

### Asteroids

![Asteroids 1](images/Asteroids_print_1.png)

### Dejiko no Mahjong

![Dejiko no Mahjong 1](images/Dejiko_no_Mahjong_print_1.png) ![Dejiko no Mahjong 2](images/Dejiko_no_Mahjong_print_2.png) ![Dejiko no Mahjong 3](images/Dejiko_no_Mahjong_print_3.png)

### Densha de go 2

![Densha de go 2 1](images/Densha_de_go_2_print_1.png) ![Densha de go 2 2](images/Densha_de_go_2_print_2.png)

### Hamster Club

![Hamster Club 1](images/Hamster_Club_print_1.png) ![Hamster Club 2](images/Hamster_Club_print_2.png) ![Hamster Club 3](images/Hamster_Club_print_3.png) ![Hamster Club 4](images/Hamster_Club_print_4.png)

### Hello Kitty no magical museum

![Hello Kitty no magical museum 1](images/Hello_Kitty_no_magical_museum_print_1.png) ![Hello Kitty no magical museum 2](images/Hello_Kitty_no_magical_museum_print_2.png) ![Hello Kitty no magical museum 3](images/Hello_Kitty_no_magical_museum_print_3.png) ![Hello Kitty no magical museum 4](images/Hello_Kitty_no_magical_museum_print_4.png) ![Hello Kitty no magical museum 5](images/Hello_Kitty_no_magical_museum_print_5.png) ![Hello Kitty no magical museum 6](images/Hello_Kitty_no_magical_museum_print_6.png)

### Links awakening DX

![Links awakening DX 1](images/Links_awakening_DX_print_1.png) ![Links awakening DX 2](images/Links_awakening_DX_print_2.png) ![Links awakening DX 3](images/Links_awakening_DX_print_3.png)

### Love hina pocket

![Love hina pocket 1](images/Love_hina_pocket_print_1.png) ![Love hina pocket 2](images/Love_hina_pocket_print_2.png) ![Love hina pocket 3](images/Love_hina_pocket_print_3.png)

### Mary kate ashley pocket planner

![Mary kate ashley pocket planner 1](images/Mary_kate_ashley_pocket_planner_print_1.png)

### McDonalds Monogatari

![McDonalds Monogatari 1](images/McDonalds_Monogatari_print_1.png) ![McDonalds Monogatari 2](images/McDonalds_Monogatari_print_2.png) ![McDonalds Monogatari 3](images/McDonalds_Monogatari_print_3.png) ![McDonalds Monogatari 4](images/McDonalds_Monogatari_print_4.png)

### Nakayoshi Cooking series 5

![Nakayoshi Cooking series 5 1](images/Nakayoshi_Cooking_series_5_print_1.png) ![Nakayoshi Cooking series 5 2](images/Nakayoshi_Cooking_series_5_print_2.png) ![Nakayoshi Cooking series 5 3](images/Nakayoshi_Cooking_series_5_print_3.png) ![Nakayoshi Cooking series 5 4](images/Nakayoshi_Cooking_series_5_print_4.png) ![Nakayoshi Cooking series 5 5](images/Nakayoshi_Cooking_series_5_print_5.png) ![Nakayoshi Cooking series 5 6](images/Nakayoshi_Cooking_series_5_print_6.png)

### Pokelmon crystal

![Pokelmon crystal 1](images/Pokelmon_crystal_print_1.png) ![Pokelmon crystal 2](images/Pokelmon_crystal_print_2.png) ![Pokelmon crystal 3](images/Pokelmon_crystal_print_3.png)

### Pokemon picross

![Pokemon picross 1](images/Pokemon_picross_print_1.png) ![Pokemon picross 2](images/Pokemon_picross_print_2.png)

### Pokemon pinball

![Pokemon pinball 1](images/Pokemon_pinball_print_1.png) ![Pokemon pinball 2](images/Pokemon_pinball_print_2.png)

### Pokemon TCG

![Pokemon TCG 1](images/Pokemon_TCG_print_1.png) ![Pokemon TCG 2](images/Pokemon_TCG_print_2.png) ![Pokemon TCG 3](images/Pokemon_TCG_print_3.png) ![Pokemon TCG 4](images/Pokemon_TCG_print_4.png)

### Super Mario Bros Deluxe

![Super Mario Bros Deluxe 1](images/Super_Mario_Bros_Deluxe_print_1.png) ![Super Mario Bros Deluxe 2](images/Super_Mario_Bros_Deluxe_print_2.png) ![Super Mario Bros Deluxe 3](images/Super_Mario_Bros_Deluxe_print_3.png) ![Super Mario Bros Deluxe 4](images/Super_Mario_Bros_Deluxe_print_4.png) ![Super Mario Bros Deluxe 5](images/Super_Mario_Bros_Deluxe_print_5.png) ![Super Mario Bros Deluxe 6](images/Super_Mario_Bros_Deluxe_print_6.png)

### Tales of Phantasia

![Tales of Phantasia 1](images/Tales_of_Phantasia_print_1.png) ![Tales of Phantasia 2](images/Tales_of_Phantasia_print_2.png) ![Tales of Phantasia 3](images/Tales_of_Phantasia_print_3.png) ![Tales of Phantasia 4](images/Tales_of_Phantasia_print_4.png) ![Tales of Phantasia 5](images/Tales_of_Phantasia_print_5.png) ![Tales of Phantasia 6](images/Tales_of_Phantasia_print_6.png)
