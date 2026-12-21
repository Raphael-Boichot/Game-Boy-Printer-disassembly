# Real printer captures replayed through the firmware

The [Game Boy Printer sniffer](https://github.com/mofosyne/GameboyPrinterSniffer) (Brian Khuu, GPL-3) holds 22 Arduino captures of real Game Boys printing (`RealCapture/*.txt`, commit `3659bd5`; several were recorded by the owner): 21 with a real Game Boy Printer, one (`Game Boy Camera on BitBoy`) with a BitBoy, a printer stand-in, whose replies are therefore not printer evidence. Each line is one packet: the bytes the Game Boy sent, with the printer's two reply bytes (`0x81`, status) in place of the last two. The captures have no timestamps.

The captures are not copied here: clone that repository and pass its `RealCapture` folder to the scripts.

| File | What it is |
|---|---|
| `parse_sniffs.py` | Reads a capture; checks sync, length (low byte first), checksum and the `0x81` reply of every packet |
| `replay_sniffs.py` | Replays one capture through the firmware in `emulator/` and compares every reply (method below) |
| `run_all.py` | Replays every capture on two workers, with its link rate from `link_rate.csv` |
| `link_rate.csv` | Link rate of each capture: Normal (8,192 Hz, 1 ms per byte) or Double (16,384 Hz, 0.5 ms per byte), from the owner's table of printer games |
| `summary.py` → `replay_results.md` | The comparison per capture, the emulated busy time of every print with its busy replies, the silences the idle reset needed, and the games that send nothing while the printer is busy |
| `variants.py` → `variants.md` | The protocol variants each game uses (static: packet sizes, compression, print arguments, polling, unusual sequences) |
| `cam_period_fit.py` | Prints the Game Boy Camera jobs of the captures with several cam revolutions (encoder pulses per turn) and measures their busy time |
| `diff_report.py`, `show.py` | Group the differences of a replay by pattern; print a replay packet by packet |

```
git clone https://github.com/mofosyne/GameboyPrinterSniffer
python3 sniffs/parse_sniffs.py GameboyPrinterSniffer/RealCapture
python3 sniffs/run_all.py GameboyPrinterSniffer/RealCapture /tmp/replay       # about 20 minutes
python3 sniffs/summary.py /tmp/replay > sniffs/replay_results.md
python3 sniffs/variants.py GameboyPrinterSniffer/RealCapture > sniffs/variants.md
```

## How a capture is replayed

Every Game Boy byte is clocked into the emulated printer at the capture's link rate (1 ms or 0.5 ms per byte; the Game Boy Camera takes 0.98 ms, camera disassembly docs §17.10), and the two reply bytes are compared with the real ones. Packets are 90 ms apart by default, about the Camera's silence between two status polls (89.1 ms in the owner's real-time capture, section 15 of `Printer_protocol.md`). Because the captures have no timestamps, time is the one thing the replay adjusts, and only in three ways, each logged:

1. **Busy polls.** At each accepted PRINT, a copy of the emulator runs the job to its end. The busy packets that follow in the capture are then spread over that time (with their own length on the link), slightly early, so that the emulator is still busy at every real busy reply. Packets that the real printer answered before busy appeared (busy is set 26 ms after PRINT) go out 1 ms apart. This even spread is only a way to keep the order of busy and idle replies; it says nothing about how a game polls. Only the Game Boy Camera code (also in the Hello Kitty Pocket Camera) has a known poll period, 100.5 ms (`Printer_protocol.md` section 15), so only its prints are used for timing (`cam_period_fit.py`); other games may poll at any rate and pause within a print.
2. **End of a job.** At the first real reply that is no longer busy (or `FF FF`), the emulator runs on until its own job ends, then the packet is sent. For a game that polls, this is under 0.5 s; for a game that sends nothing while the printer is busy, it is the rest of the print.
3. **Idle reset.** When the real printer dropped "image data full" (0x04) with no Init, the emulator is left silent until its own 0x04 drops. That silence is logged; it is the idle reset, so it must come out at about 123–133 ms (13 ticks of 10.24 ms; the replay steps in 1 ms).

Every other status bit, and every `0x81`, `FF FF` or `00` reply, is the firmware's own answer.
