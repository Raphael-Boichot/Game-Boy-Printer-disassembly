Replayed 21 captures with a real printer, 5222 packets: 5219 replies identical to the firmware in the emulator, 3 broken 0x81 (`40 83`, printer serial-port errors while printing), 0 other differences.

Also replayed: 1 capture with a BitBoy (a printer stand-in) in place of the printer, 43 packets, 43 replies identical.

| Capture | Link | Packets | Identical | Printer serial errors | Other differences |
|---|---|---|---|---|---|
| Alice in Wonderlands | Normal | 28 | 28 |  |  |
| Asteroids | Double | 113 | 113 |  |  |
| Disney Tarzan | Normal | 23 | 23 |  |  |
| Game Boy Camera 2 | Normal | 240 | 240 |  |  |
| Game Boy Camera on BitBoy (BitBoy, not a printer) | Normal | 43 | 43 |  |  |
| Game Boy Camera | Normal | 157 | 157 |  |  |
| Hello Kitty Pocket Camera | Normal | 200 | 200 |  |  |
| Hello Kitty no magical museum | Normal | 64 | 64 |  |  |
| Mary-Kate & Ashley Pocket Planner | Normal | 197 | 197 |  |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | Double | 82 | 82 |  |  |
| Nakayoshi Cooking Series 1 - Oishii Cake-ya-san | Normal | 235 | 235 |  |  |
| Nakayoshi Cooking Series 2 - Oishii Panya-san | Normal | 419 | 418 | 1 |  |
| Pokemon Trading Cards | Normal | 255 | 255 |  |  |
| Pokémon Crystal | Normal | 297 | 297 |  |  |
| Pokémon Picross | Normal | 155 | 155 |  |  |
| Rescue Heroes Fire Frenzy | Normal | 987 | 987 |  |  |
| Roadsters Trophy | Normal | 45 | 45 |  |  |
| Super Mario Bros Deluxe 2 | Double | 417 | 417 |  |  |
| Super Mario Bros Deluxe | Double | 165 | 164 | 1 |  |
| Tales of Phantasia | Normal | 734 | 734 |  |  |
| Tsuri Sensei 2 | Normal | 254 | 254 |  |  |
| Zelda Link Awakening DX | Double | 155 | 154 | 1 |  |

### Prints: busy time in the emulator and the busy replies of the capture

The captures have no timestamps. Only the Game Boy Camera code (also in the Hello Kitty Pocket Camera) has a known poll period, 100.5 ms (the owner's real-time capture, Printer_protocol.md section 15; camera disassembly docs 17.11), so only its prints give a timing check: emulated busy time / busy polls. Other games may poll at any rate and pause within a print; for them the count of busy replies is only an order of events.

| Capture | PRINT packet | Copies, margins, palette, exposure | Busy in the emulator | Busy replies in the capture | Emulated busy / busy polls (Camera code only) |
|---|---|---|---|---|---|
| Alice in Wonderlands | #20 | 01, 10, D2, 40 | 11.31 s | none: no packet until the print is over |  |
| Alice in Wonderlands | #25 | 01, 03, 47, 40 | 4.54 s | none: no packet until the print is over |  |
| Asteroids | #13 | 01, 10, E4, 80 | 11.31 s | 32 |  |
| Asteroids | #59 | 01, 00, E4, 80 | 10.18 s | 29 |  |
| Asteroids | #102 | 01, 03, E4, 80 | 13.57 s | 10 |  |
| Disney Tarzan | #20 | 01, 13, E1, 40 | 14.70 s | none: no packet until the print is over |  |
| Game Boy Camera 2 | #6 | 01, 10, E4, 7F | 4.54 s | 43 | 104 ms |
| Game Boy Camera 2 | #64 | 01, 00, E4, 7F | 7.92 s | 75 | 105 ms |
| Game Boy Camera 2 | #152 | 01, 03, E4, 7F | 9.05 s | 86 | 105 ms |
| Game Boy Camera on BitBoy | #15 | 01, 13, E4, 40 | 14.70 s | 26 |  |
| Game Boy Camera | #15 | 01, 13, E4, 7F | 14.70 s | 140 | 105 ms |
| Hello Kitty Pocket Camera | #23 | 01, 10, E4, 1A | 11.31 s | 109 | 103 ms |
| Hello Kitty Pocket Camera | #154 | 01, 03, E4, 1A | 4.54 s | 44 | 102 ms |
| Hello Kitty no magical museum | #23 | 01, 10, E4, 40 | 11.31 s | none: no packet until the print is over |  |
| Hello Kitty no magical museum | #31 | 01, 13, E4, 40 | 5.67 s | none: no packet until the print is over |  |
| Hello Kitty no magical museum | #55 | 01, 10, E4, 40 | 11.31 s | none: no packet until the print is over |  |
| Hello Kitty no magical museum | #63 | 01, 13, E4, 40 | 5.67 s | none: no packet until the print is over |  |
| Mary-Kate & Ashley Pocket Planner | #3 | 01, 00, E4, 80 | 1.15 s | 10 |  |
| Mary-Kate & Ashley Pocket Planner | #18 | 01, 00, E4, 80 | 1.15 s | 10 |  |
| Mary-Kate & Ashley Pocket Planner | #33 | 01, 00, E4, 80 | 1.15 s | 10 |  |
| Mary-Kate & Ashley Pocket Planner | #48 | 01, 00, E4, 80 | 1.15 s | 10 |  |
| Mary-Kate & Ashley Pocket Planner | #63 | 01, 00, E4, 80 | 1.15 s | 10 |  |
| Mary-Kate & Ashley Pocket Planner | #78 | 01, 00, E4, 80 | 1.15 s | 10 |  |
| Mary-Kate & Ashley Pocket Planner | #93 | 01, 00, E4, 80 | 1.15 s | 10 |  |
| Mary-Kate & Ashley Pocket Planner | #108 | 01, 00, E4, 80 | 1.15 s | 11 |  |
| Mary-Kate & Ashley Pocket Planner | #124 | 01, 00, E4, 80 | 1.15 s | 10 |  |
| Mary-Kate & Ashley Pocket Planner | #139 | 01, 00, E4, 80 | 1.15 s | 11 |  |
| Mary-Kate & Ashley Pocket Planner | #155 | 01, 00, E4, 80 | 1.15 s | 10 |  |
| Mary-Kate & Ashley Pocket Planner | #170 | 01, 00, E4, 80 | 1.15 s | 10 |  |
| Mary-Kate & Ashley Pocket Planner | #185 | 01, 00, E4, 80 | 1.15 s | 10 |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #5 | 01, 11, 03, 40 | 3.41 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #10 | 01, 00, 30, 40 | 1.15 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #15 | 01, 00, 30, 40 | 1.15 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #20 | 01, 00, 30, 40 | 1.15 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #25 | 01, 00, 30, 40 | 1.15 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #30 | 01, 00, 30, 40 | 1.15 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #35 | 01, 00, 30, 40 | 1.15 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #40 | 01, 03, 30, 40 | 4.54 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #46 | 01, 11, 03, 40 | 3.41 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #51 | 01, 00, 30, 40 | 1.15 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #56 | 01, 00, 30, 40 | 1.15 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #61 | 01, 00, 30, 40 | 1.15 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #66 | 01, 00, 30, 40 | 1.15 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #71 | 01, 00, 30, 40 | 1.15 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #76 | 01, 00, 30, 40 | 1.15 s | none: no packet until the print is over |  |
| McDonald's Monogatari Honobono Tenchou Ikusei Game | #81 | 01, 03, 30, 40 | 4.54 s | none: no packet until the print is over |  |
| Nakayoshi Cooking Series 1 - Oishii Cake-ya-san | #4 | 01, 00, 07, 40 | 1.15 s | 20 |  |
| Nakayoshi Cooking Series 1 - Oishii Cake-ya-san | #46 | 01, 00, 07, 40 | 10.18 s | 80 |  |
| Nakayoshi Cooking Series 1 - Oishii Cake-ya-san | #142 | 01, 04, 07, 40 | 11.31 s | 91 |  |
| Nakayoshi Cooking Series 2 - Oishii Panya-san | #4 | 01, 00, 07, 40 | 1.15 s | 20 |  |
| Nakayoshi Cooking Series 2 - Oishii Panya-san | #46 | 01, 00, 07, 40 | 10.18 s | 80 |  |
| Nakayoshi Cooking Series 2 - Oishii Panya-san | #148 | 01, 00, 07, 40 | 10.18 s | 80 |  |
| Nakayoshi Cooking Series 2 - Oishii Panya-san | #250 | 01, 00, 07, 40 | 10.18 s | 80 |  |
| Nakayoshi Cooking Series 2 - Oishii Panya-san | #342 | 01, 04, 07, 40 | 9.05 s | 75 |  |
| Pokemon Trading Cards | #6 | 01, 10, E4, 40 | 3.41 s | 75 |  |
| Pokemon Trading Cards | #91 | 01, 00, E4, 40 | 6.80 s | 154 |  |
| Pokemon Trading Cards | #254 | 01, 03, E4, 40 | 9.05 s | none: no packet until the print is over |  |
| Pokémon Crystal | #77 | 01, 10, E4, 40 | 10.18 s | 98 |  |
| Pokémon Crystal | #218 | 01, 03, E4, 40 | 7.92 s | 77 |  |
| Pokémon Picross | #11 | 01, 13, 00, 40 | 14.70 s | 142 |  |
| Rescue Heroes Fire Frenzy | #20 | 01, 13, E4, 40 | 14.70 s | 964 |  |
| Roadsters Trophy | #20 | 01, 13, 27, 40 | 14.70 s | 22 |  |
| Super Mario Bros Deluxe 2 | #12 | 01, 10, E4, 7F | 11.31 s | 108 |  |
| Super Mario Bros Deluxe 2 | #134 | 01, 00, E4, 7F | 10.18 s | 98 |  |
| Super Mario Bros Deluxe 2 | #246 | 01, 00, E4, 7F | 10.18 s | 98 |  |
| Super Mario Bros Deluxe 2 | #351 | 01, 03, E4, 7F | 5.67 s | 54 |  |
| Super Mario Bros Deluxe | #12 | 01, 13, E4, 7F | 14.70 s | 141 |  |
| Tales of Phantasia | #43 | 01, 10, 00, 3F | 10.18 s | 98 |  |
| Tales of Phantasia | #149 | 01, 13, 00, 3F | 5.66 s | 54 |  |
| Tales of Phantasia | #286 | 01, 10, 00, 3F | 10.18 s | 98 |  |
| Tales of Phantasia | #392 | 01, 13, 00, 3F | 5.66 s | 54 |  |
| Tales of Phantasia | #536 | 01, 10, 00, 3F | 10.18 s | 98 |  |
| Tales of Phantasia | #643 | 01, 13, 00, 3F | 5.67 s | 54 |  |
| Tsuri Sensei 2 | #82 | 01, 13, E4, 2C | 14.70 s | 148 |  |
| Zelda Link Awakening DX | #12 | 01, 13, E4, 80 | 14.70 s | 141 |  |

### Silences the idle reset needed (0x04 dropped with no Init in the capture)

22 cases needed 123 to 133 ms of silence after the last byte (the firmware: 13 ticks of 10.24 ms, about 123-133 ms; the replay steps in 1 ms): Alice in Wonderlands #27 133 ms, Game Boy Camera 2 #52 130 ms, Game Boy Camera 2 #142 124 ms, Hello Kitty Pocket Camera #137 127 ms, Mary-Kate & Ashley Pocket Planner #15 129 ms, Mary-Kate & Ashley Pocket Planner #30 129 ms, Mary-Kate & Ashley Pocket Planner #45 129 ms, Mary-Kate & Ashley Pocket Planner #60 129 ms, Mary-Kate & Ashley Pocket Planner #75 129 ms, Mary-Kate & Ashley Pocket Planner #90 129 ms, Mary-Kate & Ashley Pocket Planner #105 129 ms, Mary-Kate & Ashley Pocket Planner #121 129 ms, Mary-Kate & Ashley Pocket Planner #136 129 ms, Mary-Kate & Ashley Pocket Planner #152 129 ms, Mary-Kate & Ashley Pocket Planner #167 129 ms, Mary-Kate & Ashley Pocket Planner #182 129 ms, Nakayoshi Cooking Series 1 - Oishii Cake-ya-san #128 125 ms, Nakayoshi Cooking Series 2 - Oishii Panya-san #128 125 ms, Nakayoshi Cooking Series 2 - Oishii Panya-san #230 126 ms, Nakayoshi Cooking Series 2 - Oishii Panya-san #332 126 ms, Pokemon Trading Cards #1 125 ms, Pokémon Crystal #177 123 ms.

3 more came after a game had waited out a print with no packet (Hello Kitty no magical museum #24, Hello Kitty no magical museum #32, Hello Kitty no magical museum #56): the reset happened during that wait.


### Games that send nothing while the printer is busy

The next packet came only after the job had ended, so the emulator ran its job to the end before sending it (the time is the emulated job, not the game's wait, which is not known): Alice in Wonderlands #21, Alice in Wonderlands #26, Disney Tarzan #21, Hello Kitty no magical museum #24, Hello Kitty no magical museum #32, Hello Kitty no magical museum #56, McDonald's Monogatari Honobono Tenchou Ikusei Game #6, McDonald's Monogatari Honobono Tenchou Ikusei Game #11, McDonald's Monogatari Honobono Tenchou Ikusei Game #16, McDonald's Monogatari Honobono Tenchou Ikusei Game #21, McDonald's Monogatari Honobono Tenchou Ikusei Game #26, McDonald's Monogatari Honobono Tenchou Ikusei Game #31, McDonald's Monogatari Honobono Tenchou Ikusei Game #36, McDonald's Monogatari Honobono Tenchou Ikusei Game #41, McDonald's Monogatari Honobono Tenchou Ikusei Game #47, McDonald's Monogatari Honobono Tenchou Ikusei Game #52, McDonald's Monogatari Honobono Tenchou Ikusei Game #57, McDonald's Monogatari Honobono Tenchou Ikusei Game #62, McDonald's Monogatari Honobono Tenchou Ikusei Game #67, McDonald's Monogatari Honobono Tenchou Ikusei Game #72, McDonald's Monogatari Honobono Tenchou Ikusei Game #77. The shorter runs of other captures (under 0.5 s) only align the end of a job to the first idle reply.
