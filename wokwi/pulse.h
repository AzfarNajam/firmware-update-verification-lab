#pragma once
#include <stdint.h>

typedef enum { HEALTHY, SILENT, DELAYED } fault_t;
typedef struct { uint32_t seen, counted; } counter_t;

static inline void pulse(counter_t *c, fault_t fault) {
    ++c->seen;
    if ((fault == SILENT || (fault == DELAYED && c->seen > 50)) && c->seen % 10 == 0)
        return;
    ++c->counted;
}

static inline uint32_t diagnostic(fault_t fault) {
    counter_t isolated = {0, 0};
    for (unsigned i = 0; i < 20; ++i) pulse(&isolated, fault);
    return isolated.counted;
}
