/* prints the same first line as bench_main.c, built with the PC's own compiler */
#include <stdio.h>
#include "bench.h"

int main(void)
{
    printf("%s result %08x\n", bench_name, bench());
    return 0;
}
