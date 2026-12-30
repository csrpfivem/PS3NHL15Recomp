// [NHL 15] Legacy roster -> NHL 15 roster save. See legacy_roster.h; a step-for-step port of
// port\tools\legacy2nhl15.py (keep the two in step: the same input gives the same DB).
#include "legacy_roster.h"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <map>
#include <set>
#include <string>
#include <tuple>
#include <unordered_map>

#include "miniz.h"
#include "nhl15_roster_layout.h"

namespace fs = std::filesystem;

namespace {

uint32_t be32(const uint8_t* p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]; }
uint16_t be16(const uint8_t* p) { return (uint16_t)(p[0] << 8 | p[1]); }
void put32(uint8_t* p, uint32_t v) { p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v; }
void put16(uint8_t* p, uint16_t v) { p[0] = (uint8_t)(v >> 8); p[1] = (uint8_t)v; }

// The DB's checksum: CRC-32 poly 0x04C11DB7, MSB first, init ~0, no final xor.
uint32_t crc_msb(const uint8_t* p, size_t n)
{
    static uint32_t T[256];
    static bool init = false;
    if (!init) {
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t v = i << 24;
            for (int k = 0; k < 8; k++) v = v & 0x80000000u ? (v << 1) ^ 0x04C11DB7u : v << 1;
            T[i] = v;
        }
        init = true;
    }
    uint32_t c = 0xFFFFFFFFu;
    for (size_t i = 0; i < n; i++) c = (c << 8) ^ T[((c >> 24) ^ p[i]) & 0xFF];
    return c;
}

// ---- the EA DB ------------------------------------------------------------------------
struct Field {
    std::string name;
    uint32_t type = 0, bitoff = 0, bits = 0;   // type 0 = string (byte aligned), else an int (<= 32 bits)
};
struct Table {
    std::string name;
    size_t start = 0, rows_at = 0;
    uint32_t recb = 0;
    uint16_t cap = 0, cnt = 0;
    std::vector<Field> fields;
    const uint8_t* row(const std::vector<uint8_t>& db, size_t r) const { return db.data() + rows_at + r * recb; }
};
struct Db {
    std::vector<uint8_t> d;
    uint32_t n = 0;
    std::vector<Table> t;   // in index order
    std::map<std::string, size_t> by;
    const Table* find(const std::string& name) const
    {
        auto it = by.find(name);
        return it == by.end() ? nullptr : &t[it->second];
    }
};

bool parse_db(Db& db)
{
    const std::vector<uint8_t>& d = db.d;
    if (d.size() < 0x18 || d[0] != 'D' || d[1] != 'B') return false;
    db.n = be32(&d[0x10]);
    if (db.n == 0 || db.n > 4096 || 0x18 + (size_t)db.n * 8 > d.size()) return false;
    for (uint32_t i = 0; i < db.n; i++) {
        Table t;
        t.name.assign((const char*)&d[0x18 + 8 * i], 4);
        t.start = 0x18 + (size_t)db.n * 8 + be32(&d[0x1C + 8 * i]);
        if (t.start + 0x28 > d.size()) return false;
        const uint8_t* h = &d[t.start];
        t.recb = be32(h + 8);
        t.cap = be16(h + 0x14);
        t.cnt = be16(h + 0x16);
        const uint32_t nf = h[0x1C];
        if (t.start + 0x28 + (size_t)nf * 16 > d.size()) return false;
        for (uint32_t k = 0; k < nf; k++) {
            const uint8_t* f = &d[t.start + 0x28 + 16 * k];
            Field fl;
            fl.type = be32(f);
            fl.bitoff = be32(f + 4);
            fl.name.assign((const char*)f + 8, 4);
            fl.bits = be32(f + 12);
            if ((uint64_t)fl.bitoff + fl.bits > (uint64_t)t.recb * 8) return false;
            if (fl.type == 0 ? (fl.bitoff % 8 || fl.bits % 8) : fl.bits > 32) return false;
            t.fields.push_back(fl);
        }
        t.rows_at = t.start + 0x28 + (size_t)nf * 16;
        if (t.cnt > t.cap || t.rows_at + (size_t)t.cap * t.recb > d.size()) return false;
        db.by[t.name] = db.t.size();
        db.t.push_back(std::move(t));
    }
    return true;
}

uint32_t get_bits(const uint8_t* row, uint32_t bo, uint32_t bits)
{
    uint64_t v = 0;
    for (uint32_t i = 0; i < bits; i++) {
        const uint32_t b = bo + i;
        v = v << 1 | ((row[b >> 3] >> (7 - (b & 7))) & 1);
    }
    return (uint32_t)v;
}

void or_bits(uint8_t* row, uint32_t bo, uint32_t bits, uint32_t v)
{
    for (uint32_t i = 0; i < bits; i++)
        if ((v >> (bits - 1 - i)) & 1) row[(bo + i) >> 3] |= (uint8_t)(0x80 >> ((bo + i) & 7));
}

// ---- rows as values by field name ---------------------------------------------------------
struct Val {
    bool str = false;
    uint32_t i = 0;
    std::string s;   // a string field's raw bytes (its full width)
    bool operator==(const Val& o) const { return str == o.str && (str ? s == o.s : i == o.i); }
    bool operator!=(const Val& o) const { return !(*this == o); }
    bool operator<(const Val& o) const { return str != o.str ? str < o.str : str ? s < o.s : i < o.i; }
    std::string text() const
    {
        if (!str) return std::to_string(i);
        std::string r = s.substr(0, s.find('\0'));
        return r;
    }
};
struct ValHash {
    size_t operator()(const Val& v) const { return v.str ? std::hash<std::string>()(v.s) : std::hash<uint32_t>()(v.i) * 31 + 7; }
};

// A table's rows with a schema: the Legacy table's fields, then NHL 15 fields Legacy lacks
// (0 / empty in Legacy's rows -- what the script's dict.get default gives).
struct Rows {
    std::vector<std::string> names;
    std::unordered_map<std::string, size_t> col;
    std::set<std::string> legacy;   // fields the Legacy table has (the script's `'x' in row`)
    std::vector<std::vector<Val>> rows;
    size_t add(const std::string& n, bool str)
    {
        auto it = col.find(n);
        if (it != col.end()) return it->second;
        col[n] = names.size();
        names.push_back(n);
        Val z;
        z.str = str;
        for (auto& r : rows) r.push_back(z);
        return names.size() - 1;
    }
    bool has(const std::string& n) const { return col.count(n) != 0; }
};

Val decode_one(const uint8_t* row, const Field& f)
{
    Val v;
    if (f.type == 0) {
        v.str = true;
        v.s.assign((const char*)row + f.bitoff / 8, f.bits / 8);
    } else {
        v.i = get_bits(row, f.bitoff, f.bits);
    }
    return v;
}

Rows decode_table(const Db& db, const Table& t)
{
    Rows r;
    for (const Field& f : t.fields) {
        r.col[f.name] = r.names.size();
        r.names.push_back(f.name);
        r.legacy.insert(f.name);
    }
    for (size_t k = 0; k < t.cnt; k++) {
        std::vector<Val> row;
        for (const Field& f : t.fields) row.push_back(decode_one(t.row(db.d, k), f));
        r.rows.push_back(std::move(row));
    }
    return r;
}

// One NHL 15 (template) row by field name.
struct TRow {
    const Table* t;
    const uint8_t* p;
    Val get(const std::string& n) const
    {
        for (const Field& f : t->fields)
            if (f.name == n) return decode_one(p, f);
        return Val();
    }
};

// Counter in first-seen order (Python's Counter.most_common(1) keeps the first of equal counts).
struct Counter {
    std::vector<std::pair<Val, size_t>> items;
    std::unordered_map<Val, size_t, ValHash> at;
    void add(const Val& v)
    {
        auto it = at.find(v);
        if (it == at.end()) { at[v] = items.size(); items.push_back({ v, 1 }); }
        else items[it->second].second++;
    }
    bool has(const Val& v) const { return at.count(v) != 0; }
    bool empty() const { return items.empty(); }
    Val most_common() const
    {
        size_t best = 0;
        for (size_t i = 1; i < items.size(); i++)
            if (items[i].second > items[best].second) best = i;
        return items[best].first;
    }
};

// ---- team / league map (Legacy -> NHL 15), from the per-league id blocks of both games ----
struct Block { int lf, lc, nf, nc; };   // nf < 0: no NHL 15 slots
constexpr Block kBlocks[] = {
    { 0, 32, 0, 32 }, { 32, 30, 32, 30 }, { 62, 14, 62, 12 }, { 76, 15, 74, 14 }, { 91, 14, 88, 14 },
    { 105, 14, 102, 14 }, { 119, 12, 116, 12 }, { 131, 2, -1, 0 }, { 133, 21, 128, 21 }, { 154, 20, 149, 20 },
    { 174, 18, 169, 18 }, { 192, 22, 187, 22 }, { 214, 2, 209, 2 }, { 216, 4, 212, 4 }, { 220, 2, -1, 0 },
    { 222, 30, 216, 30 },
};
constexpr int kLegends = 211;
// league ids: Legacy 7 (Norway) and 15 (EASHL) have none
constexpr int kLeague[16] = { 0, 1, 2, 3, 4, 5, 6, -1, 7, 8, 9, 10, 11, 13, 14, -1 };

int team_of(uint32_t v)   // -1 = no NHL 15 slot
{
    for (const Block& b : kBlocks)
        if ((int)v >= b.lf && (int)v < b.lf + b.lc) return b.nf >= 0 && (int)v - b.lf < b.nc ? b.nf + (int)v - b.lf : -1;
    return -1;
}
int64_t team_raw(uint32_t v) { int t = team_of(v); return t < 0 ? -1 : t; }
int64_t team_p1(uint32_t v)   // id + 1, 0 = none (255 = universal in equipment)
{
    if (v == 0 || v == 255) return v;
    const int t = team_of(v - 1);
    return t < 0 ? -1 : t + 1;
}

struct TeamField { const char* table; const char* field; bool p1; bool clear; };   // clear: set 0, else drop the row
constexpr TeamField kTeamF[] = {
    { "cPbu", "BSXd", true, true }, { "cPbu", "yNbZ", true, true },
    { "ulGe", "BSXd", false, false },
    { "vbHh", "BSXd", true, false },
    { "nAUy", "BSXd", true, false },
    { "wgjx", "gXCm", false, false },
    { "cTuP", "gXCm", false, false },
    { "LScw", "BSXd", false, false },
    { "NDEo", "BSXd", true, false },
    { "ttOk", "qEfv", false, false }, { "ttOk", "LSre", true, true },
    { "oYeE", "qEfv", false, false },
};

struct Gear { const char* table; std::vector<const char*> fields; };
const std::vector<Gear>& gear()
{
    static const std::vector<Gear> g = {
        { "ajmx", { "RUmN", "eOOA", "xFXw", "pZUY" } },           // glove, skate, stick, helmet
        { "lVMf", { "AUIm", "RJTO", "zxmK", "xFXw", "tlOJ" } },   // goalie pad, trapper, blocker, stick, mask
        { "nAUy", { "AUIm", "RJTO", "zxmK", "xFXw", "tlOJ" } },
        { "DlJk", { "AUIm", "RJTO", "zxmK", "xFXw", "tlOJ" } },
        { "yvSd", { "koEt" } },
        { "yuHm", { "koEt" } },
    };
    return g;
}
bool goalie_table(const std::string& n) { return n == "lVMf" || n == "nAUy" || n == "DlJk"; }

std::string key2(const Val& a, const Val& b) { return a.s + '\x01' + std::to_string(a.i) + '\x02' + b.s + '\x01' + std::to_string(b.i); }

bool inflate_all(const uint8_t* src, size_t n, std::vector<uint8_t>& out, size_t guess)
{
    for (size_t cap = std::max<size_t>(guess, 1 << 20); cap <= (64u << 20); cap *= 2) {
        out.resize(cap);
        mz_ulong len = (mz_ulong)cap;
        const int r = mz_uncompress(out.data(), &len, src, (mz_ulong)n);
        if (r == MZ_OK) { out.resize(len); return true; }
        if (r != MZ_BUF_ERROR) return false;
    }
    return false;
}

// ---- EB archives ----------------------------------------------------------------------------
struct EbEntry { std::string name; uint64_t off; uint32_t size; };
bool eb_index(const fs::path& big, std::vector<EbEntry>& out)
{
    FILE* f = _wfopen(big.c_str(), L"rb");
    if (!f) return false;
    uint8_t h[0x30];
    bool ok = fread(h, 1, sizeof h, f) == sizeof h && h[0] == 'E' && h[1] == 'B';
    if (ok) {
        const uint32_t cnt = be32(h + 4), tbl = be32(h + 12), nlen = h[20];
        std::vector<uint8_t> ents((size_t)cnt * 16), names((size_t)cnt * nlen);
        ok = cnt < (1u << 20) && nlen > 2 && _fseeki64(f, 0x30, SEEK_SET) == 0 && fread(ents.data(), 1, ents.size(), f) == ents.size() &&
             _fseeki64(f, tbl, SEEK_SET) == 0 && fread(names.data(), 1, names.size(), f) == names.size();
        for (uint32_t i = 0; ok && i < cnt; i++) {
            const char* nm = (const char*)&names[(size_t)i * nlen + 2];   // u16 folder index, then the file name
            EbEntry e;
            e.name.assign(nm, strnlen(nm, nlen - 2));
            for (char& c : e.name) c = (char)tolower((unsigned char)c);
            e.off = (uint64_t)be32(&ents[(size_t)i * 16]) * 16;
            e.size = be32(&ents[(size_t)i * 16 + 8]);
            out.push_back(std::move(e));
        }
    }
    fclose(f);
    return ok;
}

bool read_nhlng(const std::vector<fs::path>& bigs, std::vector<uint8_t>& out)
{
    for (const fs::path& big : bigs) {
        std::vector<EbEntry> idx;
        if (!eb_index(big, idx)) continue;
        for (const EbEntry& e : idx) {
            if (e.name != "nhlng.db") continue;
            FILE* f = _wfopen(big.c_str(), L"rb");
            if (!f) break;
            out.resize(e.size);
            const bool ok = _fseeki64(f, (int64_t)e.off, SEEK_SET) == 0 && fread(out.data(), 1, out.size(), f) == out.size();
            fclose(f);
            if (ok && out.size() > 2 && out[0] == 'D' && out[1] == 'B') return true;   // stored raw on the NHL 15 disc
            break;
        }
    }
    return false;
}

bool head_id(const std::string& name, uint32_t& id)   // "player_<digits>.rpsgl"
{
    const char* p = "player_";
    if (name.compare(0, 7, p) != 0 || name.size() < 14 || name.compare(name.size() - 6, 6, ".rpsgl") != 0) return false;
    const std::string num = name.substr(7, name.size() - 13);
    if (num.empty() || num.size() > 9 || !std::all_of(num.begin(), num.end(), [](char c) { return c >= '0' && c <= '9'; })) return false;
    id = (uint32_t)std::stoul(num);
    return true;
}

std::set<Val> head_models(const std::vector<fs::path>& dirs)
{
    std::set<Val> out;
    std::error_code ec;
    for (const fs::path& d : dirs) {
        for (auto it = fs::directory_iterator(d, ec); !ec && it != fs::directory_iterator(); it.increment(ec)) {
            std::wstring ext = it->path().extension().wstring();
            if (_wcsicmp(ext.c_str(), L".big") != 0 || !it->is_regular_file(ec)) continue;
            std::vector<EbEntry> idx;
            eb_index(it->path(), idx);
            for (const EbEntry& e : idx) {
                Val v;
                if (head_id(e.name, v.i)) out.insert(v);
            }
        }
        ec.clear();
        for (auto it = fs::directory_iterator(d / "rendering" / "player", ec); !ec && it != fs::directory_iterator(); it.increment(ec)) {
            std::string n = it->path().filename().string();
            for (char& c : n) c = (char)tolower((unsigned char)c);
            Val v;
            if (head_id(n, v.i)) out.insert(v);
        }
        ec.clear();
    }
    return out;
}

// The file names in one folder of an EB archive (lower case), e.g. "rendering/jersey".
bool eb_folder_names(const fs::path& big, const std::string& folder, std::vector<std::string>& out)
{
    FILE* f = _wfopen(big.c_str(), L"rb");
    if (!f) return false;
    uint8_t h[0x30];
    bool ok = fread(h, 1, sizeof h, f) == sizeof h && h[0] == 'E' && h[1] == 'B';
    std::vector<uint8_t> names;
    uint32_t cnt = 0, nlen = 0, dnl = 0, ndirs = 0;
    if (ok) {
        cnt = be32(h + 4);
        const uint32_t tbl = be32(h + 12), nsize = be32(h + 16);
        nlen = h[20]; dnl = h[21]; ndirs = be16(h + 22);
        names.resize(nsize);
        ok = cnt < (1u << 20) && nlen > 2 && nsize < (64u << 20) && _fseeki64(f, tbl, SEEK_SET) == 0 &&
             fread(names.data(), 1, names.size(), f) == names.size();
    }
    fclose(f);
    if (!ok) return false;
    const size_t d0 = ((size_t)cnt * nlen + 15) / 16 * 16;
    if (d0 + (size_t)ndirs * dnl > names.size()) return false;
    std::vector<bool> want(ndirs, false);
    for (uint32_t i = 0; i < ndirs; i++) {
        const char* d = (const char*)&names[d0 + (size_t)i * dnl];
        std::string s(d, strnlen(d, dnl));
        for (char& ch : s) ch = (char)tolower((unsigned char)ch);
        want[i] = s == folder;
    }
    for (uint32_t i = 0; i < cnt; i++) {
        const uint8_t* rec = &names[(size_t)i * nlen];
        const uint32_t di = be16(rec);
        if (di >= ndirs || !want[di]) continue;
        std::string s((const char*)rec + 2, strnlen((const char*)rec + 2, nlen - 2));
        for (char& ch : s) ch = (char)tolower((unsigned char)ch);
        out.push_back(std::move(s));
    }
    return true;
}

// Jersey art NHL 15 has: rendering/jersey/texlib_<style>_<art>_<variant>.rpsgl in each folder's
// *.big and loose (disc USRDIR + composed hdd0 USRDIR, as head_models).
using JerseyKey = std::tuple<uint32_t, uint32_t, uint32_t>;
std::set<JerseyKey> jersey_art(const std::vector<fs::path>& dirs)
{
    std::set<JerseyKey> out;
    auto add = [&](const std::string& n) {
        unsigned s = 0, a = 0, v = 0;
        int end = 0;
        if (sscanf(n.c_str(), "texlib_%u_%u_%u.rpsgl%n", &s, &a, &v, &end) == 3 && (size_t)end == n.size()) out.insert({ s, a, v });
    };
    std::error_code ec;
    for (const fs::path& d : dirs) {
        for (auto it = fs::directory_iterator(d, ec); !ec && it != fs::directory_iterator(); it.increment(ec)) {
            std::wstring ext = it->path().extension().wstring();
            if (_wcsicmp(ext.c_str(), L".big") != 0 || !it->is_regular_file(ec)) continue;
            std::vector<std::string> names;
            eb_folder_names(it->path(), "rendering/jersey", names);
            for (const std::string& n : names) add(n);
        }
        ec.clear();
        for (auto it = fs::directory_iterator(d / "rendering" / "jersey", ec); !ec && it != fs::directory_iterator(); it.increment(ec)) {
            std::string n = it->path().filename().string();
            for (char& ch : n) ch = (char)tolower((unsigned char)ch);
            add(n);
        }
        ec.clear();
    }
    return out;
}

// ---- encode ---------------------------------------------------------------------------------
void encode(const Table& t, const Rows& R, const std::vector<Val>& vals, uint8_t* out, std::vector<std::string>& rep)
{
    memset(out, 0, t.recb);
    for (const Field& f : t.fields) {   // ints first, then strings over them (as the script)
        if (f.type == 0) continue;
        auto it = R.col.find(f.name);
        uint32_t x = it == R.col.end() || vals[it->second].str ? 0 : vals[it->second].i;
        if (f.bits < 32 && (x >> f.bits)) {
            rep.push_back(t.name + "." + f.name + ": " + std::to_string(x) + " does not fit " + std::to_string(f.bits) + " bits, cut");
            x &= (1u << f.bits) - 1;
        }
        or_bits(out, f.bitoff, f.bits, x);
    }
    for (const Field& f : t.fields) {
        if (f.type != 0) continue;
        auto it = R.col.find(f.name);
        if (it == R.col.end() || !vals[it->second].str) continue;
        const std::string& s = vals[it->second].s;
        memcpy(out + f.bitoff / 8, s.data(), std::min<size_t>(s.size(), f.bits / 8));
    }
}

std::string pack_roster_save(Db& T, const std::vector<uint8_t>& lay, std::vector<uint8_t>& out);
}  // namespace

RosterKind roster_kind(const std::vector<uint8_t>& d)
{
    if (d.size() < 0x30 || memcmp(d.data(), "PS3RosterFile", 13) != 0) return RosterKind::Unknown;
    const uint32_t v = be32(&d[0x14]);   // NHL 15 2, NHL Legacy 4
    return v == 2 ? RosterKind::Nhl15 : v == 4 ? RosterKind::Legacy : RosterKind::Unknown;
}

std::string fit_roster_nhl15(const std::vector<uint8_t>& in, const std::vector<fs::path>& nhlng_bigs,
                             const std::vector<fs::path>& render_dirs, std::vector<uint8_t>& out,
                             std::vector<std::string>* report)
{
    std::vector<std::string> rep;
    const RosterKind kind = roster_kind(in);
    if (kind == RosterKind::Nhl15) { out = in; return ""; }
    if (kind != RosterKind::Legacy) return "the roster's SYS-DATA is not an NHL 15 or NHL Legacy roster save";

    // layout (embedded) and NHL 15's built-in roster (the player's disc)
    std::vector<uint8_t> lay;
    if (!inflate_all(kNhl15RosterLayoutZ, sizeof kNhl15RosterLayoutZ, lay, kNhl15RosterLayoutSize) || lay.size() != kNhl15RosterLayoutSize)
        return "internal: bad roster layout";
    Db T;
    T.d.assign(lay.begin() + 0x2C, lay.end());
    if (!parse_db(T)) return "internal: bad roster layout";
    const uint32_t dbsize = be32(&T.d[8]);
    if ((size_t)dbsize + 4 != T.d.size()) return "internal: bad roster layout size";
    Db N;
    if (!read_nhlng(nhlng_bigs, N.d) || !parse_db(N)) return "cannot read NHL 15's built-in roster (nhlng.db in cacheboot.big)";

    // the Legacy roster
    const uint32_t clen = (uint32_t)in[0x2C] | (uint32_t)in[0x2D] << 8 | (uint32_t)in[0x2E] << 16 | (uint32_t)in[0x2F] << 24;
    Db L;
    if (clen > in.size() - 0x30 || !inflate_all(&in[0x30], clen, L.d, 4u << 20) || !parse_db(L)) return "the Legacy roster cannot be read";

    std::vector<uint8_t>& db = T.d;
    std::map<std::string, Rows> R;
    std::vector<const Table*> template_kept;
    for (const Table& t : T.t) {
        const Table* n = N.find(t.name);
        if (!n || n->recb != t.recb || n->fields.size() != t.fields.size() || n->cnt > t.cap)
            return "NHL 15's built-in roster does not match the roster layout (table " + t.name + ")";
        const Table* l = L.find(t.name);
        if (!l) {   // NHL 15's own rows kept
            rep.push_back(t.name + ": not in the Legacy roster, NHL 15 rows kept");
            memcpy(&db[t.rows_at], &N.d[n->rows_at], (size_t)n->cnt * t.recb);
            put16(&db[t.start + 0x16], n->cnt);
            continue;
        }
        Rows r = decode_table(L, *l);
        std::string missing, dropped;
        for (const Field& f : t.fields)
            if (!r.has(f.name)) { missing += (missing.empty() ? "" : ", ") + f.name; r.add(f.name, f.type == 0); }
        for (const Field& f : l->fields)
            if (std::none_of(t.fields.begin(), t.fields.end(), [&](const Field& g) { return g.name == f.name; }))
                dropped += (dropped.empty() ? "" : ", ") + f.name;
        if (!missing.empty()) rep.push_back(t.name + ": NHL 15 fields not in Legacy: " + missing);
        if (!dropped.empty()) rep.push_back(t.name + ": Legacy fields dropped: " + dropped);
        R[t.name] = std::move(r);
    }
    auto need_tables = { "cPbu", "ttOk", "oYeE", "OEtS", "vuqu" };
    for (const char* n : need_tables)
        if (!R.count(n)) return std::string("the Legacy roster has no ") + n + " table";
    auto c = [&](const char* tbl, const char* f) -> size_t {
        Rows& r = R[tbl];
        auto it = r.col.find(f);
        return it == r.col.end() ? r.add(f, false) : it->second;
    };
    auto trows = [&](const std::string& name) {   // NHL 15's built-in rows of a table
        std::vector<TRow> v;
        if (const Table* n = N.find(name))
            for (size_t k = 0; k < n->cnt; k++) v.push_back({ n, n->row(N.d, k) });
        return v;
    };

    // team ids
    for (const char* name : { "cPbu", "ulGe", "vbHh", "nAUy", "wgjx", "cTuP", "LScw", "NDEo", "ttOk", "oYeE" }) {
        if (!R.count(name)) continue;
        Rows& r = R[name];
        std::vector<std::vector<Val>> keep;
        size_t gone = 0;
        for (auto& row : r.rows) {
            bool ok = true;
            for (const TeamField& tf : kTeamF) {
                if (strcmp(tf.table, name) != 0 || !r.has(tf.field)) continue;
                Val& v = row[r.col[tf.field]];
                const int64_t nv = tf.p1 ? team_p1(v.i) : team_raw(v.i);
                if (nv < 0) {
                    if (tf.clear) v.i = 0;
                    else ok = false;
                } else {
                    v.i = (uint32_t)nv;
                }
            }
            if (ok) keep.push_back(std::move(row));
            else gone++;
        }
        if (gone) rep.push_back(std::string(name) + ": " + std::to_string(gone) + " row(s) of teams NHL 15 has no slot for, dropped");
        r.rows = std::move(keep);
    }
    // leagues
    {
        const size_t lg = c("ttOk", "jjMx");
        for (auto& row : R["ttOk"].rows) {
            const uint32_t v = row[lg].i;
            row[lg].i = v < 16 && kLeague[v] >= 0 ? (uint32_t)kLeague[v] : v < 16 ? 0 : v;
        }
    }
    // teams in id order, Legends from NHL 15
    for (const char* name : { "ttOk", "oYeE" }) {
        Rows& r = R[name];
        const Table* t = T.find(name);
        const size_t q = c(name, "qEfv");
        std::map<uint32_t, std::vector<Val>> by;
        for (auto& row : r.rows) by[row[q].i] = row;
        std::map<uint32_t, TRow> tpl;
        for (const TRow& tr : trows(name)) tpl.insert_or_assign(tr.get("qEfv").i, tr);
        auto from_tpl = [&](const TRow& tr) {
            std::vector<Val> row(r.names.size());
            for (size_t k = 0; k < r.names.size(); k++) {
                bool found = false;
                for (const Field& f : t->fields)
                    if (f.name == r.names[k]) { row[k] = decode_one(tr.p, f); found = true; break; }
                if (!found) row[k] = r.rows.empty() ? Val() : Val{ r.rows[0][k].str, 0, {} };
            }
            return row;
        };
        if (tpl.count(kLegends)) by[kLegends] = from_tpl(tpl.at(kLegends));
        std::vector<std::vector<Val>> rows;
        for (uint32_t k = 0; k < t->cap; k++) {
            if (by.count(k)) rows.push_back(by[k]);
            else if (tpl.count(k)) { rows.push_back(from_tpl(tpl.at(k))); rep.push_back(std::string(name) + ": team " + std::to_string(k) + " missing, NHL 15's kept"); }
            else return std::string("team ") + std::to_string(k) + " is missing from the roster's " + name;
        }
        r.rows = std::move(rows);
    }
    rep.push_back("ttOk: Legends (" + std::to_string(kLegends) + ") taken from NHL 15 (no players)");

    // player flags NHL 15 has and Legacy lacks: from the same-named NHL 15 player, else usual
    const std::vector<TRow> tcp = trows("cPbu");
    std::unordered_map<std::string, const TRow*> known;
    for (const TRow& tr : tcp) known.emplace(key2(tr.get("PedH"), tr.get("RMbQ")), &tr);   // first wins
    {
        Rows& r = R["cPbu"];
        const size_t ph = c("cPbu", "PedH"), rm = c("cPbu", "RMbQ"), cc = c("cPbu", "cciz"), lk = c("cPbu", "leKJ");
        size_t matched = 0;
        for (auto& row : r.rows) {
            auto it = known.find(key2(row[ph], row[rm]));
            const TRow* m = it == known.end() ? nullptr : it->second;
            if (m) matched++;
            row[cc] = m ? m->get("cciz") : Val{ false, 0, {} };
            row[lk] = m ? m->get("leKJ") : Val{ false, 1, {} };
        }
        rep.push_back("cPbu: " + std::to_string(matched) + " of " + std::to_string(r.rows.size()) +
                      " players matched an NHL 15 player by name (cciz/leKJ copied, else 0/1)");
    }

    // gear / head models only Legacy has art for -> the same-named NHL 15 player's, else NHL 15's most common
    {
        Rows& P = R["cPbu"];
        const size_t zi = c("cPbu", "zIBw"), ph = c("cPbu", "PedH"), rm = c("cPbu", "RMbQ"), dp = c("cPbu", "DaPp");
        std::unordered_map<Val, const TRow*, ValHash> same;   // Legacy player id -> NHL 15 player of the same name
        for (auto& row : P.rows) {
            auto it = known.find(key2(row[ph], row[rm]));
            same[row[zi]] = it == known.end() ? nullptr : it->second;
        }
        std::set<Val> valid = head_models(render_dirs);
        const bool from_render = !valid.empty();
        if (!from_render)
            for (const TRow& tr : tcp) valid.insert(tr.get("DaPp"));
        Counter heads;
        for (const TRow& tr : tcp) {
            Val v = tr.get("DaPp");
            if (valid.count(v)) heads.add(v);
        }
        if (!heads.empty()) {
            const Val common = heads.most_common();
            size_t n_same = 0, n_gen = 0;
            for (auto& row : P.rows) {
                if (valid.count(row[dp])) continue;
                auto it = same.find(row[zi]);
                const TRow* m = it == same.end() ? nullptr : it->second;
                Val mv;
                if (m && valid.count(mv = m->get("DaPp"))) { row[dp] = mv; n_same++; }
                else { row[dp] = common; n_gen++; }
            }
            rep.push_back("cPbu.DaPp: " + std::to_string(n_same + n_gen) + " head model(s) NHL 15 lacks -> same player's NHL 15 head " +
                          std::to_string(n_same) + ", generic " + common.text() + " " + std::to_string(n_gen) +
                          (from_render ? "" : " (checked against the built-in roster only)"));
        }
        // the valid set per field = values NHL 15's own rows use (goalie tables pooled)
        std::map<std::string, Counter> pool;
        for (const Gear& g : gear()) {
            const std::string key = goalie_table(g.table) ? "goalie" : g.table;
            for (const TRow& tr : trows(g.table))
                for (const char* f : g.fields) pool[key + "." + f].add(tr.get(f));
        }
        for (const Gear& g : gear()) {
            if (!R.count(g.table) || !N.find(g.table)) continue;
            Rows& r = R[g.table];
            const std::string key = goalie_table(g.table) ? "goalie" : g.table;
            const std::vector<TRow> tg = trows(g.table);
            std::unordered_map<Val, TRow, ValHash> by;   // NHL 15 player id -> its row (last wins)
            const bool tz = !tg.empty() && std::any_of(N.find(g.table)->fields.begin(), N.find(g.table)->fields.end(),
                                                       [](const Field& f) { return f.name == "zIBw"; });
            if (tz)
                for (const TRow& tr : tg) by.insert_or_assign(tr.get("zIBw"), tr);
            const bool rz = r.legacy.count("zIBw") != 0;
            for (const char* f : g.fields) {
                const Counter& ok = pool[key + "." + f];
                if (ok.empty()) continue;
                const Val common = ok.most_common();
                const size_t fc = r.has(f) ? r.col[f] : r.add(f, false);
                size_t n_same = 0, n_gen = 0;
                for (auto& row : r.rows) {
                    if (ok.has(row[fc])) continue;
                    const TRow* m = nullptr;
                    if (rz) {
                        auto it = same.find(row[r.col["zIBw"]]);
                        m = it == same.end() ? nullptr : it->second;
                    }
                    const TRow* mt = nullptr;
                    if (m) {
                        auto it = by.find(m->get("zIBw"));
                        mt = it == by.end() ? nullptr : &it->second;
                    }
                    Val mv;
                    if (mt && ok.has(mv = mt->get(f))) { row[fc] = mv; n_same++; }
                    else { row[fc] = common; n_gen++; }
                }
                if (n_same + n_gen)
                    rep.push_back(std::string(g.table) + "." + f + ": " + std::to_string(n_same + n_gen) + " model id(s) NHL 15 lacks -> same player's " +
                                  std::to_string(n_same) + ", most common (" + common.text() + ") " + std::to_string(n_gen));
            }
        }
    }

    // stock jerseys (wgjx) whose art NHL 15 lacks: Legacy numbers its jersey variants (and the AHL's
    // art ids) its own way, so many non-NHL teams ask for rendering/jersey/texlib_<style>_<art>_<variant>
    // files that exist nowhere and play solid blue with an empty jersey select. A team with no such art
    // at all -> NHL 15's own rows for that slot; a team with some -> each missing one takes the art of a
    // working jersey of the team (same light / dark first). Rows and jersey indexes stay.
    if (R.count("wgjx") && N.find("wgjx")) {
        const std::set<JerseyKey> art = jersey_art(render_dirs);
        if (art.empty()) {
            rep.push_back("wgjx: no jersey art found in the install, jerseys not checked");
        } else {
            Rows& J = R["wgjx"];
            const Table* nt = N.find("wgjx");
            const size_t tm = c("wgjx", "gXCm"), st = c("wgjx", "RLVc"), ar = c("wgjx", "LQDG"), va = c("wgjx", "TccF"),
                         fv = c("wgjx", "XOdd"), lt = c("wgjx", "rhgU");
            auto has_art = [&](const std::vector<Val>& row) { return art.count(JerseyKey{ row[st].i, row[ar].i, row[va].i }) != 0; };
            std::map<uint32_t, std::vector<std::vector<Val>>> stock;   // NHL 15 team id -> its rows (as J's columns)
            for (const TRow& tr : trows("wgjx")) {
                std::vector<Val> row(J.names.size());
                for (size_t k = 0; k < J.names.size(); k++) {
                    row[k] = Val{ false, 0, {} };
                    for (const Field& f : nt->fields)
                        if (f.name == J.names[k]) { row[k] = decode_one(tr.p, f); break; }
                }
                stock[row[tm].i].push_back(std::move(row));
            }
            std::map<uint32_t, std::vector<size_t>> by_team;
            for (size_t i = 0; i < J.rows.size(); i++) by_team[J.rows[i][tm].i].push_back(i);
            std::set<uint32_t> replace;
            size_t n_borrow = 0, n_left = 0;
            for (auto& [team, idx] : by_team) {
                std::vector<size_t> good, bad;
                for (size_t i : idx) (has_art(J.rows[i]) ? good : bad).push_back(i);
                if (bad.empty()) continue;
                if (good.empty()) {
                    auto s = stock.find(team);
                    if (s != stock.end() && std::all_of(s->second.begin(), s->second.end(), has_art)) { replace.insert(team); continue; }
                    n_left += bad.size();
                    continue;
                }
                for (size_t i : bad) {
                    size_t from = good[0];
                    for (size_t g : good)
                        if (J.rows[g][lt].i == J.rows[i][lt].i) { from = g; break; }
                    J.rows[i][st] = J.rows[from][st];
                    J.rows[i][ar] = J.rows[from][ar];
                    J.rows[i][va] = J.rows[from][va];
                    J.rows[i][fv] = J.rows[from][fv];
                    n_borrow++;
                }
            }
            if (!replace.empty()) {
                std::vector<std::vector<Val>> rows;
                std::set<uint32_t> done;
                size_t n_old = 0, n_new = 0;
                for (auto& row : J.rows) {
                    const uint32_t team = row[tm].i;
                    if (!replace.count(team)) { rows.push_back(std::move(row)); continue; }
                    n_old++;
                    if (!done.insert(team).second) continue;
                    for (const auto& s : stock[team]) { rows.push_back(s); n_new++; }
                }
                J.rows = std::move(rows);
                rep.push_back("wgjx: " + std::to_string(replace.size()) + " team(s) with no jersey art NHL 15 has -> NHL 15's own jerseys (" +
                              std::to_string(n_old) + " rows -> " + std::to_string(n_new) + ")");
            }
            if (n_borrow) rep.push_back("wgjx: " + std::to_string(n_borrow) + " jersey(s) with no art NHL 15 has -> the art of another jersey of the team");
            if (n_left) rep.push_back("wgjx: " + std::to_string(n_left) + " jersey(s) with no art and no NHL 15 jerseys for the team, left as they are");
        }
    }

    // arenas: keep ids; merge rows of the same arena (name + city) as far as the capacity needs,
    // closest pairs first, then move referenced rows past the capacity into unused slots
    {
        Rows& A = R["OEtS"];
        Rows& Tm = R["ttOk"];
        const size_t q = c("OEtS", "qEfv"), nm = c("OEtS", "cFAb"), city = c("OEtS", "DQhb");
        const size_t ad = c("ttOk", "aDub"), rp = c("ttOk", "RPbr");
        const uint16_t cap = T.find("OEtS")->cap;
        std::map<uint32_t, uint32_t> merge;
        if (A.rows.size() > cap) {
            const size_t need = A.rows.size() - cap;
            std::vector<std::string> order;
            std::map<std::string, std::vector<size_t>> groups;
            for (size_t i = 0; i < A.rows.size(); i++) {
                const std::string k = key2(A.rows[i][nm], A.rows[i][city]);
                if (!groups.count(k)) order.push_back(k);
                groups[k].push_back(i);
            }
            std::vector<std::tuple<size_t, uint32_t, uint32_t>> pairs;
            for (const std::string& k : order) {
                const auto& g = groups[k];
                for (size_t j = 1; j < g.size(); j++) {
                    size_t diff = 0;
                    for (size_t f = 0; f < A.names.size(); f++)
                        if (f != q && A.rows[g[j]][f] != A.rows[g[0]][f]) diff++;
                    pairs.emplace_back(diff, A.rows[g[j]][q].i, A.rows[g[0]][q].i);
                }
            }
            std::sort(pairs.begin(), pairs.end());
            for (size_t i = 0; i < pairs.size() && i < need; i++) merge[std::get<1>(pairs[i])] = std::get<2>(pairs[i]);
        }
        for (auto& row : Tm.rows) {
            auto it = merge.find(row[ad].i);
            if (it == merge.end()) continue;
            rep.push_back("ttOk " + row[rp].text() + ": arena " + std::to_string(it->first) + " -> " + std::to_string(it->second) + " (same arena)");
            row[ad].i = it->second;
        }
        std::set<uint32_t> used;
        for (auto& row : Tm.rows) used.insert(row[ad].i);
        std::map<uint32_t, uint32_t> remap;
        if (A.rows.size() > cap) {   // rows indexed by key == row index
            std::vector<uint32_t> free;
            for (uint32_t k = 0; k < cap; k++)
                if (!used.count(k)) free.push_back(k);
            std::vector<std::vector<Val>> keep(A.rows.begin(), A.rows.begin() + cap);
            for (uint32_t k = cap; k < A.rows.size(); k++) {
                if (!used.count(k)) { rep.push_back("OEtS: unreferenced row " + std::to_string(k) + " dropped"); continue; }
                if (free.empty()) { rep.push_back("OEtS: no free slot for row " + std::to_string(k) + ", dropped"); continue; }
                const uint32_t s = free.back();   // highest unreferenced slot
                free.pop_back();
                keep[s] = A.rows[k];
                keep[s][q].i = s;
                remap[k] = s;
                rep.push_back("OEtS: row " + std::to_string(k) + " moved to unused slot " + std::to_string(s));
            }
            A.rows = std::move(keep);
        }
        for (auto& row : Tm.rows) {
            auto it = remap.find(row[ad].i);
            if (it != remap.end()) row[ad].i = it->second;
        }
    }
    // player list vuqu (DaPp): rows for players not in the roster go first
    {
        std::set<Val> pids;
        const size_t dp = c("cPbu", "DaPp"), vd = c("vuqu", "DaPp");
        for (auto& row : R["cPbu"].rows) pids.insert(row[dp]);
        Rows& v = R["vuqu"];
        const uint16_t cap = T.find("vuqu")->cap;
        if (v.rows.size() > cap) {
            const size_t extra = v.rows.size() - cap;
            std::vector<size_t> unused;
            for (size_t i = 0; i < v.rows.size(); i++)
                if (!pids.count(v.rows[i][vd])) unused.push_back(i);
            std::set<size_t> drop(unused.size() >= extra ? unused.end() - extra : unused.begin(), unused.end());
            std::vector<std::vector<Val>> keep;
            for (size_t i = 0; i < v.rows.size(); i++)
                if (!drop.count(i)) keep.push_back(std::move(v.rows[i]));
            v.rows = std::move(keep);
            rep.push_back("vuqu: " + std::to_string(drop.size()) + " row(s) for players not in the roster dropped (" +
                          std::to_string(unused.size()) + " such rows)");
        }
    }

    // write tables
    for (const Table& t : T.t) {
        auto it = R.find(t.name);
        if (it == R.end()) continue;
        const Rows& r = it->second;
        size_t n = r.rows.size();
        if (n > t.cap) {
            rep.push_back(t.name + ": " + std::to_string(n) + " rows, NHL 15 holds " + std::to_string(t.cap) + ": last " +
                          std::to_string(n - t.cap) + " dropped");
            n = t.cap;
        }
        for (size_t k = 0; k < n; k++) encode(t, r, r.rows[k], &db[t.rows_at + k * t.recb], rep);
        memset(&db[t.rows_at + n * t.recb], 0xDB, (t.cap - n) * (size_t)t.recb);
        put16(&db[t.start + 0x16], t.name == "ttOk" || t.name == "oYeE" ? t.cap : (uint16_t)n);
    }
    if (std::string e = pack_roster_save(T, lay, out); !e.empty()) return e;

    if (report) {   // each line once
        std::set<std::string> seen;
        for (const std::string& l : rep)
            if (seen.insert(l).second) report->push_back(l);
    }
    return "";
}

// The game's built-in roster (nhlng.db) as a roster save, in the embedded layout (2026-12-08, found
// on the NHL 14 port: with no roster save the game plays nhlng.db untouched, so the roster options --
// pack teams, 32 teams, more leagues, all applied as a roster save loads -- did nothing).
std::string stock_roster_save(const std::vector<fs::path>& nhlng_bigs, std::vector<uint8_t>& out)
{
    std::vector<uint8_t> lay;
    if (!inflate_all(kNhl15RosterLayoutZ, sizeof kNhl15RosterLayoutZ, lay, kNhl15RosterLayoutSize) || lay.size() != kNhl15RosterLayoutSize)
        return "internal: bad roster layout";
    Db T;
    T.d.assign(lay.begin() + 0x2C, lay.end());
    if (!parse_db(T) || (size_t)be32(&T.d[8]) + 4 != T.d.size()) return "internal: bad roster layout";
    Db N;
    if (!read_nhlng(nhlng_bigs, N.d) || !parse_db(N)) return "cannot read NHL 15's built-in roster (nhlng.db in cacheboot.big)";
    for (const Table& t : T.t) {
        const Table* n = N.find(t.name);
        if (!n || n->recb != t.recb || n->fields.size() != t.fields.size() || n->cnt > t.cap)
            return "NHL 15's built-in roster does not match the roster layout (table " + t.name + ")";
        memcpy(&T.d[t.rows_at], &N.d[n->rows_at], (size_t)n->cnt * t.recb);
        put16(&T.d[t.start + 0x16], n->cnt);
    }
    return pack_roster_save(T, lay, out);
}

namespace {
// checksums + the save container around T's DB (header from the layout)
std::string pack_roster_save(Db& T, const std::vector<uint8_t>& lay, std::vector<uint8_t>& out)
{
    std::vector<uint8_t>& db = T.d;
    const uint32_t dbsize = be32(&db[8]);
    // checksums (= db_fix_crcs in the game's nhl_roster.cpp)
    std::vector<const Table*> order;
    for (const Table& t : T.t) order.push_back(&t);
    std::sort(order.begin(), order.end(), [](const Table* a, const Table* b) { return a->start < b->start; });
    for (const Table* t : order) put32(&db[t->start + 0x24], crc_msb(&db[t->start + 4], 0x20));
    put32(&db[0x14], crc_msb(&db[0], 0x14));
    const size_t base = 0x18 + (size_t)T.n * 8;
    for (size_t k = 0; k < order.size(); k++) {
        const size_t from = k == 0 ? 0x18 : order[k - 1]->start + 0x28, to = k == 0 ? base : order[k]->start;
        put32(&db[order[k]->start], crc_msb(&db[from], to - from));
    }
    const size_t last = order.back()->start + 0x28;
    put32(&db[dbsize - 4], crc_msb(&db[last], dbsize - 4 - last));

    // pack (= roster_pack): header from the layout, zlib DB, section size, checksums
    const size_t sec = (size_t)dbsize + 4;
    std::vector<uint8_t> comp(mz_compressBound((mz_ulong)sec));
    mz_ulong clen2 = (mz_ulong)comp.size();
    if (mz_compress2(comp.data(), &clen2, db.data(), (mz_ulong)sec, 6) != MZ_OK || clen2 + 4 > sec)
        return "the converted roster does not fit the save";
    out.assign(0x2C + sec, 0);
    memcpy(out.data(), lay.data(), 0x2C);
    put32(&out[0x24], (uint32_t)sec);
    out[0x2C] = (uint8_t)clen2; out[0x2D] = (uint8_t)(clen2 >> 8); out[0x2E] = (uint8_t)(clen2 >> 16); out[0x2F] = (uint8_t)(clen2 >> 24);
    memcpy(&out[0x30], comp.data(), clen2);
    put32(&out[0x28], crc_msb(&out[0x2C], out.size() - 0x2C) ^ 0xFFFFFFFFu);
    put32(&out[0x10], (uint32_t)mz_crc32(MZ_CRC32_INIT, &out[0x1C], out.size() - 0x1C));
    return "";
}
}  // namespace

int roster_has_32_teams(const fs::path& sys_data)
{
    std::vector<uint8_t> f;
    if (FILE* fp = _wfopen(sys_data.c_str(), L"rb")) {
        fseek(fp, 0, SEEK_END);
        const long n = ftell(fp);
        fseek(fp, 0, SEEK_SET);
        f.resize(n > 0 ? (size_t)n : 0);
        if (!f.empty() && fread(f.data(), 1, f.size(), fp) != f.size()) f.clear();
        fclose(fp);
    }
    if (f.size() < 0x32) return -1;
    const size_t clen = (size_t)f[0x2C] | (size_t)f[0x2D] << 8 | (size_t)f[0x2E] << 16 | (size_t)f[0x2F] << 24;
    Db D;
    if (clen == 0 || clen > f.size() - 0x30 || !inflate_all(&f[0x30], clen, D.d, f.size()) || !parse_db(D)) return -1;

    struct Bits { uint32_t off = 0, bits = 0; };
    auto field = [](const Table& t, const char* name) {
        for (const Field& f : t.fields) if (f.name == name) return Bits{ f.bitoff, f.bits };
        return Bits{};
    };
    const Table *teams = D.find("ttOk"), *players = D.find("cPbu");
    if (!teams || !players) return -1;
    if (field(*players, "WBbd").bits >= 6) return 1;   // the 32-team game's own saves
    const Bits on = field(*teams, "NYKk"), abbr = field(*teams, "nnsx"), art = field(*teams, "RPbr"), full = field(*teams, "JkmY");
    for (const Bits& x : { on, abbr, art, full })
        if (x.bits == 0 || (size_t)x.off + x.bits > (size_t)teams->recb * 8) return -1;
    auto str = [&](uint32_t r, Bits x) {
        const char* p = (const char*)&D.d[teams->rows_at + (size_t)r * teams->recb + x.off / 8];
        return std::string(p, strnlen(p, x.bits / 8));
    };
    bool cv = false, hn = false;
    for (uint32_t r = 222; r < std::min<uint32_t>(252, teams->cnt); r++) {
        const uint8_t* row = &D.d[teams->rows_at + (size_t)r * teams->recb];
        bool used = false;
        for (uint32_t b = on.off; b < on.off + on.bits; b++) used |= (row[b >> 3] >> (7 - (b & 7))) & 1;
        if (!used) continue;
        const std::string a = str(r, abbr), g = str(r, art), n = str(r, full);
        auto is = [&](const char* x) { return a == x || g == x; };
        auto has = [&](const char* x) { return n.find(x) != std::string::npos; };
        cv |= is("CV") || is("CVF") || is("CVB") || has("Firebirds") || has("Coachella");
        hn |= is("HEN") || is("HSK") || has("Silver Knights") || has("Henderson");
    }
    return cv && hn ? 1 : 0;
}
