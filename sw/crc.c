#include "bench.h"

/* CRC-32 as used by Ethernet and zip. The well known check value for "123456789" is
   cbf43926. Written one bit at a time, but clang 23 recognizes the pattern and
   replaces the inner loop with a lookup in a 256 entry table. */
const char bench_name[] = "crc";

static uint32_t crc32(const uint8_t *p, int n)
{
    uint32_t crc = 0xffffffff;
    while (n--) {
        crc ^= *p++;
        for (int k = 0; k < 8; k++)
            crc = crc & 1 ? crc >> 1 ^ 0xedb88320 : crc >> 1;
    }
    return ~crc;
}

uint32_t bench(void)
{
    static const uint8_t check[] = "123456789";
    static uint8_t buf[1024];
    uint32_t seed = 99;
    if (crc32(check, 9) != 0xcbf43926)
        return 0xdeadbeef;
    for (int i = 0; i < 1024; i++)
        buf[i] = (uint8_t)next_random(&seed);
    return crc32(buf, 1024);
}
