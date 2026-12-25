#include <stddef.h>
#include "soc.h"

void put_char(char c)
{
    while (UART_BUSY)
        ;
    UART_DATA = (uint8_t)c;
}

void put_str(const char *s)
{
    while (*s)
        put_char(*s++);
}

/* subtracts powers of ten because there is no divide instruction */
void put_dec(uint32_t v)
{
    static const uint32_t tens[] = {1000000000, 100000000, 10000000, 1000000, 100000,
                                    10000, 1000, 100, 10, 1};
    int started = 0;
    for (int i = 0; i < 10; i++) {
        char d = '0';
        while (v >= tens[i]) {
            v -= tens[i];
            d++;
        }
        if (d != '0' || started || i == 9) {
            put_char(d);
            started = 1;
        }
    }
}

void put_hex(uint32_t v)
{
    for (int i = 28; i >= 0; i -= 4)
        put_char("0123456789abcdef"[v >> i & 15]);
}

/* clang calls these by name even in freestanding code */
#ifndef __riscv_zmmul
uint32_t __mulsi3(uint32_t a, uint32_t b)
{
    uint32_t sum = 0;
    while (b) {
        if (b & 1)
            sum += a;
        a <<= 1;
        b >>= 1;
    }
    return sum;
}
#endif

void *memcpy(void *dst, const void *src, size_t n)
{
    volatile uint8_t *d = dst;
    const uint8_t *s = src;
    while (n--)
        *d++ = *s++;
    return dst;
}

void *memset(void *dst, int c, size_t n)
{
    volatile uint8_t *d = dst;
    while (n--)
        *d++ = (uint8_t)c;
    return dst;
}
