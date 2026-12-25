#include "bench.h"
#include "soc.h"

static void line(const char *label, uint32_t v)
{
    put_str(label);
    put_dec(v);
    put_char('\n');
}

int main(void)
{
    uint32_t c = CYCLES, n = INSTRET, l = LOAD_STALLS, s = SQUASHED;
    uint32_t result = bench();
    c = CYCLES - c;
    n = INSTRET - n;
    l = LOAD_STALLS - l;
    s = SQUASHED - s;

    put_str(bench_name);
    put_str(" result ");
    put_hex(result);
    put_char('\n');
    line("cycles ", c);
    line("instructions ", n);
    line("load stalls ", l);
    line("squashed ", s);
    return 0;
}
