// Dev tool: the launcher's roster fit (legacy_roster.cpp) on one file, to check it against
// port\tools\legacy2nhl15.py.
//   test_roster <roster SYS-DATA> <out SYS-DATA> <cacheboot.big> <render folder>...
#include <cstdio>
#include <filesystem>
#include <string>
#include <vector>

#include "legacy_roster.h"

int wmain(int argc, wchar_t** argv)
{
    if (argc < 4) {
        fprintf(stderr, "usage: test_roster <roster SYS-DATA> <out SYS-DATA> <cacheboot.big> [render folder...]\n");
        return 2;
    }
    std::vector<uint8_t> in;
    if (FILE* f = _wfopen(argv[1], L"rb")) {
        uint8_t b[65536];
        size_t n;
        while ((n = fread(b, 1, sizeof b, f)) > 0) in.insert(in.end(), b, b + n);
        fclose(f);
    }
    std::vector<std::filesystem::path> render;
    for (int i = 4; i < argc; i++) render.push_back(argv[i]);
    std::vector<uint8_t> out;
    std::vector<std::string> rep;
    const std::string err = fit_roster_nhl15(in, { argv[3] }, render, out, &rep);
    for (const std::string& l : rep) printf("%s\n", l.c_str());
    if (!err.empty()) {
        fprintf(stderr, "error: %s\n", err.c_str());
        return 1;
    }
    FILE* f = _wfopen(argv[2], L"wb");
    if (!f) return 1;
    fwrite(out.data(), 1, out.size(), f);
    fclose(f);
    printf("wrote %zu bytes\n", out.size());
    return 0;
}
