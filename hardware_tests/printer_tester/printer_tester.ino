/*
  Game Boy Printer hypothesis tester (Arduino as the Game Boy), fully autonomous.
  Derived from Raphaël Boichot's "Game Boy Printer standalone tester" (The-Arduino-SD-Game-Boy-Printer,
  Research/Game_Boy_Printer_standalone_tester, 2025): same wiring, same bit loop (80.7 us bits on the analyser).

  No computer needed on the Arduino: power it from a USB charger, a power bank or a battery, and keep the
  computer's USB port for the logic analyser. At power-on it runs every test once, in order:
    test 0  waits for the printer (switch it on after the Arduino: the capture then holds the power-on),
    the tests listed in RUN_TESTS (below), then stops.
  The logic analyser on CLOCK, SOUT (Arduino -> printer) and SIN (printer -> Arduino) records everything;
  the replies are compared with the emulator's (hardware_tests/expected.txt) from the capture afterwards.

  Wiring (as the original tester): pin 2 CLOCK, pin 3 Arduino -> printer, pin 4 printer -> Arduino, GND.
  Optional 4th analyser channel on pin 5 (MARK): high during each test, starting with as many 1 ms pulses
  as the test number (test 0: no pulse). Tests are also 2 s apart, so the capture can be cut without it.
  LED (pin 13) at the end: steady = every compared reply as expected, fast blinking = at least one differs.
  Serial (115200 baud) still prints the log if a computer happens to be connected; it is not needed.
  Paper: most tests print one to four short jobs (hardware_tests/README.md); test 14 prints three 9-band jobs.
*/

const byte CLOCK_PIN = 2;
const byte TX_PIN = 3;   // Arduino -> printer (the printer's SIN)
const byte RX_PIN = 4;   // printer -> Arduino (the printer's SOUT)
const byte LED_PIN = 13;
const byte MARK_PIN = 5;  // optional analyser channel: test markers

// The tests run at power-on, in this order. Test 0 waits until the printer answers; keep it first.
// Full run below; for a single test, e.g. { 0, 25 }
const byte RUN_TESTS[] = { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 19, 20, 21, 22, 23, 24, 25 };
const byte HALF_US = 30; // half a bit: 80.7 us per bit with the pin overhead (about 12.4 kHz, measured)

// Types first: the Arduino IDE puts its function prototypes before the first function,
// so every type a function uses must be declared above it.
// payload: kind 0 none, 1 = the pair (a, b) repeated, 2 = zeros, 3 = bytes in RAM, 4 = four grey levels (white to black, 5 tiles each)
struct Payload {
  byte kind, a, b;
  const byte *p;
  word n;
};
const Payload NONE = { 0, 0, 0, 0, 0 };
struct Reply { byte r1, r2; };

// ------------------------------------------------------------------ link layer
byte xfer(byte b) {  // one byte, MSB first; the bit is read on the rising edge, like a Game Boy
  byte r = 0;
  for (int8_t j = 7; j >= 0; j--) {
    digitalWrite(CLOCK_PIN, LOW);
    digitalWrite(TX_PIN, bitRead(b, j));
    delayMicroseconds(HALF_US);
    digitalWrite(CLOCK_PIN, HIGH);
    bitWrite(r, j, digitalRead(RX_PIN));
    delayMicroseconds(HALF_US);
  }
  return r;
}

Payload fill(byte a, byte b, word n) { Payload x = { 1, a, b, 0, n }; return x; }
Payload zeros(word n) { Payload x = { 2, 0, 0, 0, n }; return x; }
Payload ram(const byte *p, word n) { Payload x = { 3, 0, 0, p, n }; return x; }
const word BAND = 640;               // 2 tile rows of 20 tiles = one printed band
#define LIGHT fill(0xFF, 0x00, BAND)  // colour 1 everywhere
#define BLACK fill(0xFF, 0xFF, BAND)  // colour 3 everywhere
const Payload STRIPES = { 4, 0, 0, 0, BAND };  // colours 0, 1, 2, 3 from left to right

byte pbyte(const Payload &pl, word i) {
  if (pl.kind == 1) return (i & 1) ? pl.b : pl.a;
  if (pl.kind == 3) return pl.p[i];
  if (pl.kind == 4) { byte c = ((i >> 4) % 20) / 5; return ((c >> (i & 1)) & 1) ? 0xFF : 0x00; }
  return 0;
}

// Options of one packet
bool optBad = false;        // send a wrong checksum (both bytes XOR 0x01)
int optPauseAt = -1;        // pause before byte number optPauseAt, counted from 0 (0 = the 0x88; 3 = after the first three bytes 88 33 0F, the labels' "after byte 3")
word optPauseMs = 0;
word optGapUs = 0;          // extra silence before the first reply byte

Reply packet(byte cmd, byte comp, const Payload &pl) {
  word n = pl.n;
  word sum = cmd + comp + (n & 0xFF) + (n >> 8);
  for (word i = 0; i < n; i++) sum += pbyte(pl, i);
  if (optBad) sum ^= 0x0101;
  byte head[6] = { 0x88, 0x33, cmd, comp, (byte)(n & 0xFF), (byte)(n >> 8) };
  word total = 6 + n + 4;
  Reply r;
  for (word i = 0; i < total; i++) {
    if ((int)i == optPauseAt) delay(optPauseMs);
    byte b;
    if (i < 6) b = head[i];
    else if (i < 6 + n) b = pbyte(pl, i - 6);
    else if (i == 6 + n) b = sum & 0xFF;
    else if (i == 7 + n) b = sum >> 8;
    else b = 0;
    if (i == 7 + n) {  // checksum high byte, the gap and the first reply byte without any interrupt
      noInterrupts();
      xfer(b);
      if (optGapUs) delayMicroseconds(optGapUs);
      r.r1 = xfer(0);
      interrupts();
      i++;
      continue;
    }
    noInterrupts();
    byte got = xfer(b);
    interrupts();
    if (i == 9 + n) r.r2 = got;
  }
  optBad = false; optPauseAt = -1; optGapUs = 0;
  digitalWrite(LED_PIN, HIGH); delay(5); digitalWrite(LED_PIN, LOW);  // 5 ms after every packet, as the tester always did
  return r;
}

// ------------------------------------------------------------------ reporting
unsigned long t0;
int nPass = 0, nFail = 0;
void hex2(byte b) { if (b < 0x10) Serial.print('0'); Serial.print(b, HEX); }

// label, the reply, and the expected reply (-1: just print it)
Reply show(const __FlashStringHelper *label, Reply r, long expect) {
  Serial.print(F("  ")); Serial.print(millis() - t0); Serial.print(F(" ms  ")); Serial.print(label);
  Serial.print(F(" -> ")); hex2(r.r1); Serial.print(' '); hex2(r.r2);
  if (expect >= 0) {
    bool ok = (r.r1 == (expect >> 8)) && (r.r2 == (expect & 0xFF));
    Serial.print(F("   expected ")); hex2(expect >> 8); Serial.print(' '); hex2(expect & 0xFF);
    Serial.print(ok ? F("   PASS") : F("   FAIL"));
    if (ok) nPass++; else nFail++;
  }
  Serial.println();
  return r;
}
#define P(cmd, comp, pl, label, expect) show(F(label), packet(cmd, comp, pl), expect)
#define INQ(label, expect) P(0x0F, 0, NONE, label, expect)

void prep() { packet(0x01, 0, NONE); delay(100); }  // Init, reply not checked, then 100 ms

const byte PRINT_ARGS[4] = { 1, 0x13, 0xE4, 0x40 };  // 1 sheet, margins 1 before / 3 after, palette E4, exposure 40
#define PRINT_PL ram(PRINT_ARGS, 4)

// status polls every `every` ms until not busy (and at least 300 ms); prints every change of the reply
void pollUntilIdle(word every) {
  unsigned long start = millis();
  long last = -1;
  while (millis() - start < 60000UL) {
    delay(every);
    Reply r = packet(0x0F, 0, NONE);
    long v = ((long)r.r1 << 8) | r.r2;
    if (v != last) {
      Serial.print(F("    poll at ")); Serial.print(millis() - start); Serial.print(F(" ms: "));
      hex2(r.r1); Serial.print(' '); hex2(r.r2); Serial.println();
      last = v;
    }
    if (r.r1 == 0x81 && !(r.r2 & 0x02) && millis() - start > 300) break;
  }
}

void rawZeros(const __FlashStringHelper *label, byte count) {
  Serial.print(F("  ")); Serial.print(label); Serial.print(F(" -> printer sent"));
  byte got[32];
  for (byte i = 0; i < count; i++) { noInterrupts(); got[i] = xfer(0); interrupts(); }
  for (byte i = 0; i < count; i++) { Serial.print(' '); hex2(got[i]); }
  Serial.println();
  delay(5);
}

// ------------------------------------------------------------------ the tests
// The expected values come from hardware_tests/expected.txt (the firmware in the emulator).
void test(int k) {
  t0 = millis();
  Serial.println(); Serial.print(F("== test ")); Serial.println(k);
  switch (k) {
    case 0: {  // power-on: answered FF FF during the start-up homing (about 1.6 s in the emulator, 1.75 s on the owner's printer); waits for the printer
      long last = -1; unsigned long s = millis(), good = 0;
      while (true) {
        Reply r = packet(0x0F, 0, NONE);
        long v = ((long)r.r1 << 8) | r.r2;
        if (v != last) { Serial.print(F("    ")); Serial.print(millis() - s); Serial.print(F(" ms: ")); hex2(r.r1); Serial.print(' '); hex2(r.r2); Serial.println(); last = v; }
        if (r.r1 == 0x81) { if (!good) good = millis(); if (millis() - good > 3000UL) break; } else good = 0;
        delay(45);
      }
      break;
    }
    case 1:  // checksum flag: reported in the reply to the NEXT packet (Printer_protocol.md section 4, section 17 row 11)
      prep();
      optBad = true; INQ("INQ with a bad checksum", 0x8100);
      INQ("INQ", 0x8101);
      INQ("INQ", 0x8100);
      break;
    case 2:  // a data packet with a bad checksum is rolled back: only the light grey band prints
      prep();
      optBad = true; P(0x04, 0, BLACK, "DATA black, bad checksum", 0x8100);
      P(0x04, 0, LIGHT, "DATA light grey", 0x8101);
      P(0x04, 0, NONE, "EMPTY", 0x8108);
      P(0x02, 0, PRINT_PL, "PRINT", 0x8108);
      pollUntilIdle(100);
      Serial.println(F("  Paper: ONE light grey band, no black band."));
      break;
    case 3:  // a Print with a bad checksum does nothing; the reply to Init after a job shows 0x04
      prep();
      P(0x04, 0, LIGHT, "DATA light grey", 0x8100);
      P(0x04, 0, NONE, "EMPTY", 0x8108);
      optBad = true; P(0x02, 0, PRINT_PL, "PRINT with a bad checksum", 0x8108);
      for (byte i = 0; i < 10; i++) { delay(100); packet(0x0F, 0, NONE); }
      INQ("INQ 1.1 s later (no print)", 0x8104);
      P(0x02, 0, PRINT_PL, "PRINT", 0x8104);
      pollUntilIdle(100);
      INQ("INQ", 0x8104);
      P(0x01, 0, NONE, "INIT", 0x8104);
      INQ("INQ", 0x8100);
      Serial.println(F("  Paper: nothing during the first second, then ONE light grey band."));
      break;
    case 4:  // a status poll clears "unprocessed data" (0x08) before its own reply
      prep();
      P(0x04, 0, LIGHT, "DATA", 0x8100);
      INQ("INQ", 0x8100);
      INQ("INQ", 0x8100);
      P(0x04, 0, LIGHT, "DATA", 0x8100);
      P(0x04, 0, NONE, "EMPTY", 0x8108);
      INQ("INQ", 0x8104);
      prep();
      break;
    case 5:  // Print without the empty data packet: packet error in its reply, no print
      prep();
      P(0x04, 0, LIGHT, "DATA", 0x8100);
      P(0x02, 0, PRINT_PL, "PRINT (no EMPTY before it)", 0x8118);
      delay(200); INQ("INQ 200 ms later", 0x8100);
      delay(1000); INQ("INQ 1.2 s later", 0x8100);
      Serial.println(F("  Paper: nothing."));
      break;
    case 6:  // data length: 0x3FF accepted, 0x400 is a packet error
      prep();
      P(0x04, 0, zeros(0x3FF), "DATA length 0x3FF", 0x8100);
      INQ("INQ", 0x8100);
      prep();
      P(0x04, 0, zeros(0x400), "DATA length 0x400", 0x8110);
      INQ("INQ", 0x8110);
      prep();
      break;
    case 7: {  // memory: 9 bands; the 10th (black) is acknowledged and not printed
      prep();
      for (byte i = 0; i < 9; i++) P(0x04, 0, LIGHT, "DATA light grey", i ? 0x8108 : 0x8100);
      P(0x04, 0, BLACK, "DATA 10, black", 0x8108);
      P(0x04, 0, NONE, "EMPTY", 0x8108);
      P(0x02, 0, PRINT_PL, "PRINT", 0x8108);
      pollUntilIdle(100);
      Serial.println(F("  Paper: NINE light grey bands, no black band."));
      break;
    }
    case 8: {  // compression: c >= 0x80 repeats the next byte (c & 0x7F) + 2 times; FE FF x 5 = 640 x FF
      static const byte rle[10] = { 0xFE, 0xFF, 0xFE, 0xFF, 0xFE, 0xFF, 0xFE, 0xFF, 0xFE, 0xFF };
      prep();
      P(0x04, 1, ram(rle, 10), "DATA compressed black (10 bytes)", 0x8100);
      P(0x04, 0, LIGHT, "DATA light grey", 0x8100);
      P(0x04, 0, NONE, "EMPTY", 0x8108);
      P(0x02, 0, PRINT_PL, "PRINT", 0x8108);
      pollUntilIdle(100);
      Serial.println(F("  Paper: a band only partly black, then light grey: the next packet comes before the black run is expanded (test 15)."));
      break;
    }
    case 9:  // 16 zero bytes after a job: a bad sync byte, the printer posts an Init
      prep();
      P(0x04, 0, LIGHT, "DATA", 0x8100); P(0x04, 0, NONE, "EMPTY", 0x8108); P(0x02, 0, PRINT_PL, "PRINT", 0x8108);
      pollUntilIdle(100);
      INQ("INQ after the job", 0x8104);
      rawZeros(F("16 x 00"), 16);
      delay(20);
      INQ("INQ", 0x8100);
      break;
    case 10:  // 16 zero bytes while printing: every poll answered FF FF until the job ends
      prep();
      P(0x04, 0, LIGHT, "DATA", 0x8100); P(0x04, 0, NONE, "EMPTY", 0x8108); P(0x02, 0, PRINT_PL, "PRINT", 0x8108);
      delay(200);
      rawZeros(F("16 x 00 while printing"), 16);
      pollUntilIdle(50);
      Serial.println(F("  Expected: FF FF at every poll until the job ends, then 81 04."));
      break;
    case 11:  // Break during a print; data after 3 s of silence (the idle reset has lifted the Break block)
      prep();
      for (byte i = 0; i < 9; i++) packet(0x04, 0, LIGHT);
      packet(0x04, 0, NONE);
      P(0x02, 0, PRINT_PL, "PRINT 9 bands", 0x8108);
      delay(1000);
      P(0x08, 0, NONE, "BREAK 1 s later", 0x8102);
      delay(100); INQ("INQ", 0x8106);
      delay(100); INQ("INQ", 0x8104);
      delay(100); INQ("INQ", 0x8104);
      delay(3000);
      INQ("INQ 3 s later", 0x8100);
      P(0x04, 0, LIGHT, "DATA", 0x8100);
      INQ("INQ", 0x8100);
      P(0x01, 0, NONE, "INIT", 0x8100);
      INQ("INQ", 0x8100);
      P(0x04, 0, LIGHT, "DATA", 0x8100);
      INQ("INQ", 0x8100);
      prep();
      Serial.println(F("  Paper: the print stops after about 1 s, well before 9 bands."));
      break;
    case 12:  // unknown commands: acknowledged, nothing happens
      prep();
      P(0x03, 0, NONE, "command 0x03", 0x8100);
      INQ("INQ", 0x8100);
      P(0x04, 0, LIGHT, "DATA", 0x8100);
      P(0x7F, 0, NONE, "command 0x7F", 0x8108);
      INQ("INQ", 0x8100);
      prep();
      break;
    case 13:  // the 5.12 ms timeout between two bytes of a packet
      prep();
      optPauseAt = 3; optPauseMs = 4; INQ("INQ, 4 ms pause after byte 3", 0x8100);
      INQ("INQ", 0x8100);
      optPauseAt = 3; optPauseMs = 7; INQ("INQ, 7 ms pause after byte 3", 0xFFFF);
      INQ("INQ", 0x8100);
      INQ("INQ", 0x8100);
      break;
    case 14: {  // reply timing with a fast clock while printing (the Hamster Club effect; the sketch's bits are 80.7 us, 12.4 kHz): silence before the first reply byte
      const word gaps[6] = { 0, 15, 30, 45, 60, 90 };
      word polls[2][6], broken[2][6];
      for (byte g = 0; g < 6; g++) { polls[0][g] = polls[1][g] = broken[0][g] = broken[1][g] = 0; }
      prep();
      for (byte rep = 0; rep < 50; rep++)  // idle
        for (byte g = 0; g < 6; g++) {
          optGapUs = gaps[g]; Reply r = packet(0x0F, 0, NONE); delay(25);
          polls[0][g]++; if (r.r1 != 0x81) broken[0][g]++;
        }
      for (byte job = 0; job < 3; job++) {  // printing: three 9-band jobs
        prep();
        for (byte i = 0; i < 9; i++) packet(0x04, 0, LIGHT);
        packet(0x04, 0, NONE); packet(0x02, 0, PRINT_PL);
        delay(100);
        unsigned long s = millis(); byte g = 0;
        while (millis() - s < 30000UL) {
          optGapUs = gaps[g]; Reply r = packet(0x0F, 0, NONE); delay(25);
          if (r.r1 == 0x81 && !(r.r2 & 0x02)) break;  // job over
          polls[1][g]++;
          if (r.r1 != 0x81) {
            broken[1][g]++;
            Serial.print(F("  broken reply, gap ")); Serial.print(gaps[g]); Serial.print(F(" us: ")); hex2(r.r1); Serial.print(' '); hex2(r.r2); Serial.println();
          }
          g = (g + 1) % 6;
        }
      }
      Serial.println(F("  gap (us)   idle: polls broken   printing: polls broken"));
      for (byte g = 0; g < 6; g++) {
        Serial.print(F("  ")); Serial.print(gaps[g]); Serial.print(F("\t\t")); Serial.print(polls[0][g]); Serial.print('\t'); Serial.print(broken[0][g]);
        Serial.print(F("\t\t")); Serial.print(polls[1][g]); Serial.print('\t'); Serial.println(broken[1][g]);
      }
      Serial.println(F("  Expected (Printer_protocol.md section 16): no broken reply while idle; while printing, broken replies only at the short gaps."));
      break;
    }
    case 15: {  // a compressed run is expanded after its packet; a data packet that comes too soon is read as RLE until the slot is full
      static const byte rle[10] = { 0xFE, 0xFF, 0xFE, 0xFF, 0xFE, 0xFF, 0xFE, 0xFF, 0xFE, 0xFF };
      const word waits[3] = { 5, 20, 100 };
      for (byte j = 0; j < 3; j++) {
        prep();
        P(0x04, 1, ram(rle, 10), "DATA compressed black (10 bytes)", 0x8100);
        delay(waits[j]);
        Serial.print(F("  waited ")); Serial.print(waits[j]); Serial.println(F(" ms more"));
        P(0x04, 0, LIGHT, "DATA light grey", j == 2 ? 0x8108 : 0x8100);  // 08 once the compressed packet is committed
        P(0x04, 0, NONE, "EMPTY", 0x8108);
        P(0x02, 0, PRINT_PL, "PRINT", 0x8108);
        pollUntilIdle(100);
        delay(1000);
      }
      Serial.println(F("  Paper, three jobs of two bands: see hardware_tests/expected.txt (what is cut, what is lost)."));
      break;
    }
    case 16:  // the idle reset: 0x04 kept or cleared after a silence of 110 to 140 ms (firmware: 13 ticks of 10.24 ms)
      for (byte sil = 110; sil <= 140; sil++) {
        prep();
        packet(0x04, 0, NONE);         // the empty data packet sets 0x04
        packet(0x0F, 0, NONE);         // lifts the mask on 0x04
        delay(sil - 5);                // the packet already waited 5 ms
        show(F("INQ after the silence"), packet(0x0F, 0, NONE), -1);
      }
      Serial.println(F("  Expected: 81 04 up to a silence of about 123-133 ms, then 81 00 (the analyser gives the exact silences)."));
      break;
    case 18:  // Init right after Print is executed and the print still runs; 40 ms after, it is refused
      prep();
      P(0x04, 0, LIGHT, "DATA", 0x8100); P(0x04, 0, NONE, "EMPTY", 0x8108); P(0x02, 0, PRINT_PL, "PRINT", 0x8108);
      P(0x01, 0, NONE, "INIT right after PRINT", 0x8100);
      pollUntilIdle(100);
      prep();
      P(0x04, 0, LIGHT, "DATA", 0x8100); P(0x04, 0, NONE, "EMPTY", 0x8108); P(0x02, 0, PRINT_PL, "PRINT", 0x8108);
      delay(35);
      P(0x01, 0, NONE, "INIT 40 ms after PRINT", 0x810A);
      pollUntilIdle(100);
      Serial.println(F("  Expected polls: 02 then 00 (first job), 0E then 04 (second job). Paper: two light grey bands."));
      break;
    case 19:  // palette: 0x00 prints like 0xE4; 0x1B inverts
    case 20: {  // exposure: 0x00 lighter, 0x7F darker than 0x40; 0x80 and above print like 0x40
      const byte pals[4] = { 0xE4, 0x00, 0x1B, 0 }, expos[4] = { 0x00, 0x40, 0x7F, 0x80 };
      byte jobs = (k == 19) ? 3 : 4;
      for (byte j = 0; j < jobs; j++) {
        byte args[4] = { 1, 0x13, (k == 19) ? pals[j] : (byte)0xE4, (k == 19) ? (byte)0x40 : expos[j] };
        prep();
        P(0x04, 0, STRIPES, "DATA 4 grey levels", 0x8100);
        P(0x04, 0, NONE, "EMPTY", 0x8108);
        Serial.print(F("  palette ")); hex2(args[2]); Serial.print(F(" exposure ")); hex2(args[3]); Serial.println();
        P(0x02, 0, ram(args, 4), "PRINT", 0x8108);
        pollUntilIdle(100);
      }
      if (k == 19) Serial.println(F("  Paper: white, light, dark, black from left to right twice (E4 and 00), then reversed (1B)."));
      else Serial.println(F("  Paper: exposure 00 lighter, 7F darker than 40; 80 the same as 40."));
      break;
    }
    case 21: {  // packet errors (no paper)
      static const byte three[3] = { 1, 0x13, 0xE4 };
      prep(); P(0x04, 0, NONE, "EMPTY", 0x8100); P(0x04, 0, NONE, "second EMPTY", 0x8110); INQ("INQ", 0x8114);
      prep(); P(0x04, 2, LIGHT, "DATA compression 2", 0x8110); INQ("INQ", 0x8110);
      prep(); P(0x04, 0, NONE, "EMPTY", 0x8100); P(0x04, 0, LIGHT, "DATA after EMPTY", 0x8110); INQ("INQ", 0x8114);
      prep(); P(0x04, 0, LIGHT, "DATA", 0x8100); P(0x04, 0, NONE, "EMPTY", 0x8108); P(0x02, 0, ram(three, 3), "PRINT with 3 arguments", 0x8118); INQ("INQ", 0x8114);
      prep(); P(0x04, 1, zeros(0x400), "DATA compressed, length 0x400", 0x8100); INQ("INQ", 0x8100);
      prep();
      break;
    }
    case 22:  // Break while idle, then data; Break during a Print job's first feed, then data after 3 s
      prep();
      P(0x08, 0, NONE, "BREAK while idle", 0x8100); P(0x04, 0, LIGHT, "DATA", 0x8100); INQ("INQ", 0x8100);
      P(0x01, 0, NONE, "INIT", 0x8100); P(0x04, 0, LIGHT, "DATA", 0x8100); INQ("INQ", 0x8100);
      prep();
      for (byte i = 0; i < 3; i++) packet(0x04, 0, LIGHT);
      packet(0x04, 0, NONE);
      P(0x02, 0, PRINT_PL, "PRINT 3 bands", 0x8108);
      delay(1000); P(0x08, 0, NONE, "BREAK", 0x8102);
      delay(3000);
      P(0x04, 0, BLACK, "DATA black, no INIT", 0x8100); P(0x04, 0, NONE, "EMPTY", 0x8108); P(0x02, 0, PRINT_PL, "PRINT", 0x8108);
      pollUntilIdle(100);
      Serial.println(F("  Paper: nothing for the broken job, then one BLACK band (emulator)."));
      break;
    case 23:  // data after a print without Init: a new image
      prep();
      P(0x04, 0, LIGHT, "DATA", 0x8100); P(0x04, 0, NONE, "EMPTY", 0x8108); P(0x02, 0, PRINT_PL, "PRINT", 0x8108);
      pollUntilIdle(100);
      P(0x04, 0, BLACK, "DATA black, no INIT", 0x8100); P(0x04, 0, NONE, "EMPTY", 0x8108); P(0x02, 0, PRINT_PL, "PRINT", 0x8108);
      pollUntilIdle(100);
      Serial.println(F("  Paper: one light grey band, then ONE black band (not light grey + black)."));
      break;
    case 24: {  // copies, feed only, Print while printing
      static const byte two[4] = { 2, 0x00, 0xE4, 0x40 }, feed[4] = { 0, 0x03, 0xE4, 0x40 };
      prep(); P(0x04, 0, LIGHT, "DATA", 0x8100); P(0x04, 0, NONE, "EMPTY", 0x8108); P(0x02, 0, ram(two, 4), "PRINT 2 copies, no margins", 0x8108); pollUntilIdle(100);
      prep(); P(0x04, 0, NONE, "EMPTY", 0x8100); P(0x02, 0, ram(feed, 4), "PRINT 0 sheets, margin 3 (feed only)", 0x8100); pollUntilIdle(100);
      prep(); P(0x04, 0, LIGHT, "DATA", 0x8100); P(0x04, 0, NONE, "EMPTY", 0x8108); P(0x02, 0, PRINT_PL, "PRINT", 0x8108);
      delay(500); P(0x02, 0, PRINT_PL, "PRINT again while printing", 0x8102); pollUntilIdle(100);
      Serial.println(F("  Paper: two light grey bands with no gap; a blank feed; one light grey band."));
      break;
    }
    case 25: {  // a Break while a band prints blocks data until Init or the idle reset
      static const byte nomargin[4] = { 1, 0x00, 0xE4, 0x40 };
      prep();
      for (byte i = 0; i < 3; i++) packet(0x04, 0, LIGHT);
      packet(0x04, 0, NONE);
      P(0x02, 0, ram(nomargin, 4), "PRINT 3 bands, no margins", 0x8108);
      delay(1500);
      P(0x08, 0, NONE, "BREAK 1.5 s later (printing a band)", 0x8102);
      P(0x04, 0, BLACK, "DATA right after", -1);
      INQ("INQ", -1);
      for (byte i = 0; i < 30; i++) { delay(100); packet(0x0F, 0, NONE); }
      INQ("INQ after 3 s of polls", 0x8104);
      P(0x04, 0, BLACK, "DATA", 0x8114);
      INQ("INQ", 0x8114);
      delay(300);
      P(0x04, 0, BLACK, "DATA after 300 ms of silence", 0x8100);
      INQ("INQ", 0x8100);
      P(0x01, 0, NONE, "INIT", 0x8100);
      P(0x04, 0, BLACK, "DATA", 0x8100); P(0x04, 0, NONE, "EMPTY", 0x8108); P(0x02, 0, ram(nomargin, 4), "PRINT", 0x8108);
      pollUntilIdle(100);
      Serial.println(F("  Paper: two of the three light grey bands (the one in progress at the Break is finished), then one black band."));
      break;
    }
    default:
      Serial.println(F("  no such test"));
  }
}

void mark(int k) {  // MARK high for the whole test, with k 1-ms pulses at its start
  for (int i = 0; i < k; i++) { digitalWrite(MARK_PIN, HIGH); delay(1); digitalWrite(MARK_PIN, LOW); delay(1); }
  digitalWrite(MARK_PIN, HIGH);
}

void setup() {
  pinMode(LED_PIN, OUTPUT);
  pinMode(MARK_PIN, OUTPUT);
  pinMode(CLOCK_PIN, OUTPUT);
  pinMode(TX_PIN, OUTPUT);
  pinMode(RX_PIN, INPUT_PULLUP);
  digitalWrite(MARK_PIN, LOW);
  digitalWrite(CLOCK_PIN, HIGH);
  digitalWrite(TX_PIN, LOW);
  Serial.begin(115200);  // no wait for a computer: the tester runs on its own
  Serial.println(F("Game Boy Printer hypothesis tester, autonomous run"));
  delay(1000);
  for (byte n = 0; n < sizeof(RUN_TESTS); n++) {
    int k = RUN_TESTS[n];
    mark(k);
    test(k);
    digitalWrite(MARK_PIN, LOW);
    delay(2000);  // 2 s of silence between tests (each test starts with its own Init)
  }
  digitalWrite(CLOCK_PIN, HIGH);
  digitalWrite(TX_PIN, LOW);
  Serial.println(); Serial.print(F("End. PASS ")); Serial.print(nPass); Serial.print(F("  FAIL ")); Serial.println(nFail);
}

void loop() {  // end of the run: LED steady if every compared reply matched, fast blinking otherwise
  digitalWrite(LED_PIN, HIGH);
  if (nFail) { delay(100); digitalWrite(LED_PIN, LOW); delay(100); }
}
