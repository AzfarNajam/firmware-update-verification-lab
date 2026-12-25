// Application model only. The LED reports the isolated diagnostic, not secure boot.
#include "pulse.h"
constexpr int BUTTON = 4, LED = 5;
fault_t mode = HEALTHY;
counter_t meter = {0, 0};

void showModel() {
  meter = {0, 0};
  unsigned n = diagnostic(mode);
  digitalWrite(LED, n == 20);
  Serial.printf("MODEL mode=%d test=%u/20 P1=%s\n", mode, n, n == 20 ? "confirm" : "revert");
}

void reading() {
  Serial.printf("MODEL generated=%u counted=%u lost=%u\n",
                meter.seen, meter.counted, meter.seen - meter.counted);
}

void automatic() {
  showModel();
  // Observe the candidate even if the model would have reverted it.
  for (int i = 0; i < 100; ++i) {
    pulse(&meter, mode);
    delay(10);
  }
  reading();
}

void setup() {
  pinMode(BUTTON, INPUT_PULLUP);
  pinMode(LED, OUTPUT);
  Serial.begin(115200);
  delay(300);
  Serial.println("MODEL | button = one pulse | h healthy | s silent | d delayed | a run 100 | r clear");
  automatic();
}

void loop() {
  if (Serial.available()) {
    switch (Serial.read()) {
      case 'h': mode = HEALTHY; automatic(); break;
      case 's': mode = SILENT; automatic(); break;
      case 'd': mode = DELAYED; automatic(); break;
      case 'a': automatic(); break;
      case 'r': showModel(); break;
    }
  }
  static bool previous = HIGH;
  bool current = digitalRead(BUTTON);
  if (previous && !current) {
    pulse(&meter, mode);
    reading();
  }
  if (previous != current) delay(25);
  previous = current;
}
