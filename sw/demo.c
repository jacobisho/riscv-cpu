/* Board demo. Prints a greeting, then ten times a second copies the switches to the LEDs
   and counts on the hex display. SW9 up ends the program, which turns LEDR9 on. */
#include "soc.h"

int main(void)
{
    uint32_t count = 0;
    put_str("Hello from RV32I\n");
    for (;;) {
        uint32_t sw = SWITCHES;
        LEDS = sw;
        HEX_DIGITS = ++count;
        if (sw & 0x200)
            break;
        TIMER_US = 100000;
        while (TIMER_US)
            ;
    }
    put_str("rounds ");
    put_dec(count);
    put_char('\n');
    return 0;
}
