#ifndef SOC_H
#define SOC_H
#include <stdint.h>

#define IO(offset) (*(volatile uint32_t *)(0x20000000u + (offset)))
#define UART_DATA   IO(0x00)
#define UART_BUSY   IO(0x04)
#define LEDS        IO(0x08)
#define HEX_DIGITS  IO(0x0c)
#define SWITCHES    IO(0x10)
#define TIMER_US    IO(0x14)
#define CYCLES      IO(0x18)
#define INSTRET     IO(0x1c)
#define LOAD_STALLS IO(0x20)
#define SQUASHED    IO(0x24)

void put_char(char c);
void put_str(const char *s);
void put_dec(uint32_t v);
void put_hex(uint32_t v);

#endif
