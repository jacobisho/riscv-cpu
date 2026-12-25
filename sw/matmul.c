#include "bench.h"

#define N 16
const char bench_name[] = "matmul";
static int32_t a[N][N], b[N][N], c[N][N];

uint32_t bench(void)
{
    uint32_t seed = 12345, h = 0;
    for (int i = 0; i < N; i++)
        for (int j = 0; j < N; j++) {
            a[i][j] = (int32_t)(next_random(&seed) & 0xfff) - 2048;
            b[i][j] = (int32_t)(next_random(&seed) & 0xfff) - 2048;
        }
    for (int i = 0; i < N; i++)
        for (int j = 0; j < N; j++) {
            int32_t sum = 0;
            for (int k = 0; k < N; k++)
                sum += a[i][k] * b[k][j];
            c[i][j] = sum;
        }
    for (int i = 0; i < N; i++)
        for (int j = 0; j < N; j++)
            h = (h << 5 | h >> 27) ^ (uint32_t)c[i][j];
    return h;
}
