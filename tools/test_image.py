#!/usr/bin/env python3
"""Draw the printer's built-in self-test image (ROM 0xDDEE-0xE06D: 40 tiles, 2 rows of 20, 160 x 16 pixels) at 4x.

  python3 tools/test_image.py [ROM] [OUT.png]

Writes printer_test_image.png by default. Grey levels: 0 white, 3 black (Printer_protocol.md section 10).
"""
import os, sys
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
rom = open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'TMP87C840_Toshiba_printer_ROM.bin'), 'rb').read()
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'printer_test_image.png')
img = rom[0xDDEE - 0x8000:0xDDEE - 0x8000 + 640]
im = Image.new('L', (160, 16))
for r in range(16):
    for x in range(160):
        t = r // 8 * 20 + x // 8; y = r % 8; b = 7 - x % 8
        v = (img[t * 16 + 2 * y] >> b) & 1 | ((img[t * 16 + 2 * y + 1] >> b) & 1) << 1
        im.putpixel((x, r), 255 - 85 * v)
im.resize((640, 64), Image.NEAREST).save(out)
print(out)
