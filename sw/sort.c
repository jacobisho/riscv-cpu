#include "bench.h"

#define N 256
const char bench_name[] = "sort";
static int32_t v[N];

static void quicksort(int32_t *a, int lo, int hi)
{
    while (lo < hi) {
        int32_t pivot = a[(lo + hi) >> 1];
        int i = lo, j = hi;
        while (i <= j) {
            while (a[i] < pivot)
                i++;
            while (a[j] > pivot)
                j--;
            if (i <= j) {
                int32_t t = a[i];
                a[i++] = a[j];
                a[j--] = t;
            }
        }
        quicksort(a, lo, j);
        lo = i;
    }
}

uint32_t bench(void)
{
    uint32_t seed = 2463534242u, h = 0;
    for (int i = 0; i < N; i++)
        v[i] = (int32_t)next_random(&seed);
    quicksort(v, 0, N - 1);
    for (int i = 0; i < N; i++) {
        if (i && v[i - 1] > v[i])
            return 0xdeadbeef;
        h = (h << 5 | h >> 27) ^ (uint32_t)v[i];
    }
    return h;
}
