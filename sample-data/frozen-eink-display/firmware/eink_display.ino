// Frozen E-Ink Display — demo sketch for the LastKnownGood sample project.
//
// Symptom this demo reproduces: the display performs its first refresh and
// then freezes with the BUSY line stuck HIGH.
//
// The bug: the wiring was recently moved so BUSY is physically on GPIO 26,
// but this firmware polls GPIO 25 (see PIN_BUSY below). The controller keeps
// waiting on a pin that never changes.

#include <SPI.h>

// --- Pin map (ESP32-S3 -> Waveshare 7.5" e-ink HAT) ---
static const int PIN_BUSY = 25;  // BUSY pin changed from GPIO 26 to GPIO 25
static const int PIN_RST  = 26;
static const int PIN_DC   = 27;
static const int PIN_CS   = 15;

static const unsigned long BUSY_TIMEOUT_MS = 30000;

void epdReset() {
  digitalWrite(PIN_RST, LOW);
  delay(20);
  digitalWrite(PIN_RST, HIGH);
  delay(20);
}

void epdCommand(uint8_t command) {
  digitalWrite(PIN_DC, LOW);
  digitalWrite(PIN_CS, LOW);
  SPI.transfer(command);
  digitalWrite(PIN_CS, HIGH);
}

bool epdWaitUntilIdle() {
  unsigned long start = millis();
  while (digitalRead(PIN_BUSY) == HIGH) {
    Serial.println("BUSY = HIGH");
    delay(500);
    if (millis() - start > BUSY_TIMEOUT_MS) {
      return false;  // stuck — this is what the demo project diagnoses
    }
  }
  return true;
}

void setup() {
  Serial.begin(115200);
  Serial.println("Boot OK");

  pinMode(PIN_BUSY, INPUT);
  pinMode(PIN_RST, OUTPUT);
  pinMode(PIN_DC, OUTPUT);
  pinMode(PIN_CS, OUTPUT);
  SPI.begin();

  Serial.println("init display");
  epdReset();
  epdCommand(0x04);  // power on

  Serial.println("refresh start");
  epdCommand(0x12);  // refresh
  if (!epdWaitUntilIdle()) {
    Serial.println("refresh timed out: BUSY never went LOW");
  }
}

void loop() {
  delay(1000);
}
