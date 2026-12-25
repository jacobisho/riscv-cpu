#ifndef BENCH_H
#define BENCH_H
#include <stdint.h>

/* each benchmark file defines these, and also compiles on a PC for comparison */
extern const char bench_name[];
uint32_t bench(void);

static inline uint32_t next_random(uint32_t *s)
{
    *s ^= *s << 13;
    *s ^= *s >> 17;
    *s ^= *s << 5;
    return *s;
}

#endif
