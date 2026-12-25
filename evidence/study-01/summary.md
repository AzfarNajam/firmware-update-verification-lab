# ESP32-C3 confirmation study

60 main trials · 102 launches with trial inputs including pilots and controls.
Flagged rows across all groups = 2.

Times are host milliseconds from the selection attempt. Values show median (range).
A dash means no correct service window within the single observed window.

| Build | Policy | Completed | Confirmed | Reverted | Lost pulses | No correct window | Ready (ms) | Correct (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| healthy | P0 | 10/10 | 10 | 0 | 0 | 0 | 617.2 (411.3–691.7) | 682.8 (422.4–887.8) |
| healthy | P1 | 9/10 | 9 | 0 | 0 | 0 | 641.9 (382.6–666.6) | 739.5 (487.4–917.2) |
| Paired P1 − P0 | 9 pairs | | 0 | | 0 | | 13.4 (-38.2–78.9) | |
| silent | P0 | 10/10 | 10 | 0 | 100 | 10 | 626.8 (447.8–738.1) | — |
| silent | P1 | 10/10 | 0 | 10 | 0 | 0 | 1455.3 (901.0–1527.8) | 1563.5 (1043.9–1752.2) |
| Paired P1 − P0 | 10 pairs | | -10 | | -100 | | 777.7 (453.2–901.3) | |
| delayed | P0 | 10/10 | 10 | 0 | 50 | 10 | 662.6 (613.9–775.4) | — |
| delayed | P1 | 9/10 | 9 | 0 | 45 | 9 | 645.5 (609.8–677.5) | — |
| Paired P1 − P0 | 9 pairs | | 0 | | 0 | | -29.3 (-93.5–24.0) | |

## Separate controls

| Run | Fixture | Policy | Reset | Decision | Service |
|---|---|---|---|---|---|
| [controls-01](logs/controls-01.log) | healthy | P0 | after_select | confirmed | healthy · 100 |
| [controls-02](logs/controls-02.log) | healthy | P1 | after_select | confirmed | healthy · 100 |
| [controls-03](logs/controls-03.log) | healthy | P0 | before_confirm | reset_revert | A · 100 |
| [controls-04](logs/controls-04.log) | healthy | P1 | before_confirm | reset_revert | A · 100 |
| [controls-05](logs/controls-05.log) | healthy | P0 | after_confirm | confirmed | healthy · 100 |
| [controls-06](logs/controls-06.log) | healthy | P1 | after_confirm | confirmed | healthy · 100 |
| [controls-07](logs/controls-07.log) | altered | P1 | none | rejected | A · 100 |
| [controls-08](logs/controls-08.log) | wrong | P1 | none | rejected | A · 100 |
| [controls-09](logs/controls-09.log) | below | P1 | none | blocked_floor | A · 100 |
| [controls-10](logs/controls-10.log) | older | P1 | none | confirmed | older · 100 |
