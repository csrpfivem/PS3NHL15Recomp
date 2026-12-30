/* #395: no spans made for this game (NHL_LOADSKIP is off by default; tools/nhl_code_spans.py makes them) */
#include <stdint.h>
extern const uint32_t g_nhl_code_span[][2]; extern const int g_nhl_code_span_n;
const uint32_t g_nhl_code_span[][2] = { { 0, 0 } };
const int g_nhl_code_span_n = 0;
