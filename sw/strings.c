#include "bench.h"

/* counts words and letters in a text, mostly byte loads and unpredictable branches */
const char bench_name[] = "strings";
static const char text[] =
    "The pipeline has five stages. Fetch reads an instruction, decode works out what it "
    "means, execute does the arithmetic, memory loads or stores, and write back saves the "
    "result. Five instructions are in progress at once, so a new one can finish every cycle.";

uint32_t bench(void)
{
    uint32_t words = 0, h = 0;
    uint8_t count[26] = {0};
    for (int pass = 0; pass < 8; pass++) {
        int in_word = 0;
        for (const char *p = text; *p; p++) {
            char c = *p;
            if (c >= 'A' && c <= 'Z')
                c += 'a' - 'A';
            if (c >= 'a' && c <= 'z') {
                count[c - 'a']++;
                if (!in_word)
                    words++;
                in_word = 1;
            } else {
                in_word = 0;
            }
        }
    }
    for (int i = 0; i < 26; i++)
        h = (h << 5 | h >> 27) ^ count[i];
    return h ^ words << 16;
}
