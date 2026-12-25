# Browser counter

Choose Arduino in the [ESP32-C3 editor](https://wokwi.com/projects/new/choose-board/esp32-c3). Use the three files in this folder as sketch.ino, pulse.h and diagram.json. The sketch starts with 100 healthy pulses. Send a single letter in the serial monitor.

| Input | Meaning | Expected output |
| --- | --- | --- |
| h | Healthy | 20/20, LED on, 100/100 |
| s | Every tenth lost | 18/20, LED off, 90/100 |
| d | Every tenth after 50 lost | 20/20, LED on, 95/100 |
| a | Repeat current candidate | New 100-event sample |
| r then P | Clear then press the button | One manual pulse |

The LED shows the model's decision. For teaching, the sketch keeps the candidate running even when its diagnostic fails. The actual flash, boot and recovery evidence comes from QEMU. The project is local and has no public Wokwi URL.
