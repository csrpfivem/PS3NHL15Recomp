# Building NHL 15 Native

This repository has no game code in it. A build has three stages:

1. **Install your copy with the launcher.** This gives you a decrypted EBOOT.
2. **Lift the game.** This turns your EBOOT into C/C++ (the PPU and SPU code).
3. **Compile** the lifted code together with the port.

Stage 1 needs nothing from the game to build. Stages 2 and 3 need your EBOOT.

> **Status:** (the steps up to v1.0.x; see "Extra steps since v1.1.0" below) NHL 15 Native was made from the NHL Legacy port. NHL 15's code has its own
> addresses, so the NHL Legacy hook tables do not apply. NHL 15's hooks are re-applied by
> their own scripts (`tools/nhl15_hooks.py`, `tools/nhl15_league_hooks.py`,
> `tools/nhl15_more_leagues_hooks.py`). Unlike NHL Legacy's, this pipeline **has not yet been
> re-run from a clean copy of the repository**, and one hand edit is not scripted (see
> "Known hand edits" below). The full history of every change is in
> `docs/notes/LOCAL_PATCHES.md` (#351 onwards are the NHL 15 work).

---

## Prerequisites (Windows x64)

- **Visual Studio 2022 Build Tools**: the "Desktop development with C++" workload, for the
  MSVC headers/libs and the Windows SDK. The compiler itself is clang-cl.
- **LLVM for Windows** (clang-cl + lld-link). Development used LLVM 23.1.3.
  - `tools/devenv.cmd` expects it extracted to
    `toolchain/clang+llvm-23.1.3-x86_64-pc-windows-msvc/` at the repo root.
  - It also expects the VS 2022 Build Tools at their default path.
  - Edit both lines in `devenv.cmd` if your setup differs.
  - The PGO profile needs a clang at least as new as the one that wrote it.
- **CMake** 3.20+ and **Ninja**.
- **Python** 3.10+.
- About 40 GB free disk space and 32 GB of RAM. The lifted sources are large: with the PGO
  profile, building more than about 4 files at once can run clang out of memory (it then
  crashes with 0xC0000005); use `-j 4` if that happens.

Every command below runs from the repo root through `tools\devenv.cmd`, which sets up
the MSVC environment and puts the LLVM toolchain on `PATH`. To put the commands in a
`.bat` file, write `call tools\devenv.cmd ...`; without `call`, the batch file stops after
the first one.

---

## 1. Build the launcher and install your copy

```bat
tools\devenv.cmd cmake -S nhl\launcher -B nhl\build_launcher -G Ninja -DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl -DCMAKE_BUILD_TYPE=Release
tools\devenv.cmd cmake --build nhl\build_launcher
```

1. Run `nhl\build_launcher\NHLLauncher.exe` and point it at:
   - your disc (`.iso` or a folder holding `PS3_GAME`): US BLUS31436;
   - the official 1.01 update (`.pkg` or a folder).
2. When it finishes, the install folder holds `data\eboot.elf` (the decrypted 1.01 EBOOT)
   and the game files laid out for the native exe.
3. Copy `NHL15.exe` (from stage 3) into the install folder, beside `NHLLauncher.exe`.

## 2. Lift the game

First copy your decrypted EBOOT (`<install>\data\eboot.elf`) to `bin\EBOOT_v101.elf` at
the repo root. Every lift step reads it from there (`bin/` is git-ignored).

**PPU.** Use the ps3recomp loader and lifter with exactly these options. `--code-end` and
`--chunks 256` matter: without them the lifter promotes data past the end of the code to
functions and writes a different split. NHL 15's code ends at `0x1ab62b4` (NHL Legacy's at
`0x1a62e4c`).

```bat
python ps3recomp\ps3recomp-master\tools\ppu_loader.py bin\EBOOT_v101.elf -o nhl\out
python ps3recomp\ps3recomp-master\tools\ppu_lifter.py bin\EBOOT_v101.elf --functions nhl\out\EBOOT_v101.functions.json --hle-stubs nhl\out\EBOOT_v101.imports.json --code-end 0x1ab62b4 --chunks 256 --output nhl\port\recompiled
```

Then run the post-lift steps, the 32-team lift and the SPU lift, in this order:
- `nhl_t32_extract.py` needs the stock functions exactly as lifted, so it runs before the
  hooks;
- the hook scripts patch the SPU code and the 32-team copies as well, so they run last.

```bat
python -I tools\nhl_restore_preamble.py
python -I tools\nhl_ppu_flags.py "nhl\port\recompiled\ppu_recomp_*.cpp"
python -I tools\nhl_t32_lift.py nhl\t32\t32_patch_nhl15.json nhl\t32\baseline --baseline
python -I tools\nhl_t32_lift.py nhl\t32\t32_patch_nhl15.json nhl\t32\patched
python -I tools\nhl_ppu_flags.py "nhl\t32\baseline\recompiled\ppu_recomp_*.cpp"
python -I tools\nhl_ppu_flags.py "nhl\t32\patched\recompiled\ppu_recomp_*.cpp"
python -I tools\nhl_t32_extract.py
python -I tools\nhl_t32_bagm.py
python -I tools\nhl_spu_lift.py
python -I tools\nhl15_hooks.py
python -I tools\nhl15_more_leagues_hooks.py
python -I tools\nhl15_league_hooks.py
python -I tools\nhl_pack_hooks.py
python -I tools\nhl_376_hooks.py
python -I tools\nhl15_hooks.py --check
python -I tools\nhl15_more_leagues_hooks.py --check
python -I tools\nhl15_league_hooks.py --check
python -I tools\nhl_pack_hooks.py --check
python -I tools\nhl_376_hooks.py --check
```

The steps do this:
- `nhl_restore_preamble.py` puts the hand-tuned preamble back on `ppu_recomp.h`, from
  `nhl/port/handwritten/`.
- `nhl_ppu_flags.py` removes dead CR/XER flag writes (LOCAL_PATCHES #272). Keep the
  pattern in quotes: the script expands it itself, and the file list is too long for one
  Windows command line.
- The two `nhl_t32_lift.py` runs lift the EBOOT twice more (#329):
  - once unchanged (`--baseline`);
  - once with the 32-team patch written into a copy. For NHL 15 that is
    `nhl/t32/t32_patch_nhl15.json`: Puck Peak's NHL Legacy patch (`t32_patch.json`, MIT)
    placed at NHL 15's addresses by `tools/nhl15_t32_patch.py`. The file is in the repo;
    regenerating it needs an NHL Legacy EBOOT and lift (see that script's header).

  `nhl_t32_extract.py` compares the two lifts (with NHL 15's year rewrites by default;
  `--legacy` is for NHL Legacy):
  - it writes every function the patch changes as a `func_X_t32` copy into
    `nhl/port/nhl_t32_funcs.cpp`;
  - it puts a switch line into each stock function: the copy runs while 32 teams is on.

  Each lift takes about as long as the main one.
- `nhl_t32_bagm.py` adds the Be a GM 32-team fixes to `nhl/port/nhl_t32_funcs.cpp`: NHL 15's
  own six AHL divisions with all 32 clubs (Puck Peak's builder makes NHL Legacy's four) and
  the draft's playoff round from the team manager (without them Be a GM crashes at season
  end / in the draft with 32 teams on). It changes nothing when they are already in.
- `nhl_spu_lift.py` lifts the Job Manager stage-0 kernel, the SPU programs and the jobs into
  `nhl/port/spu/`. It then runs `nhl_spu_dual.py` to write the AVX2 twin into
  `nhl/port/spu_avx2/`. This takes a few minutes. `docs/notes/SPU_RECON.md` explains the
  layout.
- `nhl15_hooks.py` re-inserts the port's hooks into the lifted PPU and SPU code at NHL 15's
  addresses: skip-intro, Press Start / RefPack, heap slack, timing steps, save-back, VP6
  bridge, no-crowd, native Edge, and the SPU speedups (native EALayer3 decode, command-table
  scan, DMA helper loop). The header of the script lists each hook with its NHL Legacy twin.
- `nhl15_more_leagues_hooks.py` and `nhl15_league_hooks.py` apply the league and team hooks
  (#332-#339: more leagues, team packs, Season groups), including those in the 32-team copies.
- `--check` must report every hook as present.

### Known hand edits

These are in the release build but not re-applied by a script. Redo them after a fresh lift:
- **Ice ads for pack leagues** (`nhl/port/recompiled/ppu_recomp_019.cpp`): at the entry of
  `func_0021E084` (the game mode's centre-ice ad pick, a switch on the league), leagues 22-31
  are mapped to a team pack's `[league] ice_ads = <0-14>` through `nhl_ice_ads_league`
  (`nhl_hle.cpp`). Without it, pack leagues show no ice ads.

### Extra steps since v1.1.0 (speed)

These run after the steps above, in this order. Each edits the lifted code in place, except the last,
which writes `nhl/port/recompiled_opt` (the build uses it while the CMake option `NHL_PPU_OPT` is on).

> **Not checked from a clean lift yet.** The release tree got these steps one at a time during
> development, and some of the `nhl_e4xx.py` scripts also edit runtime files that are already changed
> in this repository, so they may stop with "not found" there. If you only want a build that is known to
> work from scratch, use the tag before v1.1.0.

1. SPU: `nhl_spu_opt.py`, `nhl_spu_bss.py`, then `nhl_crowd_hooks.py <repo>`.
2. PPU: `nhl_blend_guard.py`, `nhl_nocrowd_fix.py`, then the lifted-code parts of `nhl_e407.py`,
   `nhl_e411.py` and `nhl_e413.py`.
3. `nhl_ppu_vmx.py` (after everything that matches the lifter's own text), then `nhl_e415.py`.
4. `nhl_ppu_opt.py`, always last. Run it again after any change to the lifted code, or the change is
   not in the exe.

What each does is in `docs/notes/LOCAL_PATCHES.md`, #390 to #416. `nhl_e409.py`, `nhl_e409b.py`,
`nhl_e410.py`, `nhl_e412.py` and `nhl_e414.py` only edited files that are in this repository already;
they are kept as a record.

## 3. Compile

```bat
tools\devenv.cmd cmake -S nhl\port -B nhl\build -G Ninja ^
  -DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl -DCMAKE_BUILD_TYPE=Release ^
  "-DPS3RECOMP_DIR=%CD%\ps3recomp\ps3recomp-master" ^
  "-DRECOMP_DIR=%CD%\nhl\port\recompiled" "-DSPU_DIR=%CD%\nhl\port\spu" ^
  "-DNHL_PGO_USE=%CD%\nhl\pgo\n15416.profdata"
tools\devenv.cmd cmake --build nhl\build -j 4
```

Keep the quotes: without them a repo path with spaces breaks the configure step. The build
compiles about 1 GB of generated C/C++ and takes a while. The CMake target is still named
`NHLLegacy` (inherited from the NHL Legacy project); the exe it writes is `NHL15.exe`.

These are the release settings, and they are also the defaults:
- `NHL_PPU_FMA=ON`, `NHL_PPU_V3=ON`: the lifted PPU code is built for x86-64-v3 (AVX2/FMA).
- `NHL_SPU_ARCH=ON`, `NHL_SPU_AVX512=ON`, `NHL_SPU_DUAL=ON`: AVX-512 SPU code plus an AVX2
  copy, picked at startup.
- `NHL_SPU_FAST_FLOAT=ON`: the AVX2 SPU copy rounds floats like RPCS3 does.
- `NHL_SPU_SCALAR_INT=OFF`.

Optional settings:
- `NHL_PGO_USE`: drop it for a plain build (slower).
- `NHL_PGO_GEN=ON`: builds an instrumented exe, if you want to record your own profile.
  It writes its counters to `LLVM_PROFILE_FILE` every 30 s; merge them with
  `llvm-profdata merge`. Note that the shipped profile only matches the lift it was recorded
  on, so a different lift gets less out of it.
- `NHL_ORDER_FILE=nhl\port\nhl_hot.order`: an optional hot-function link order (#283).
  Release builds leave it empty.

## Running

The easiest way: put `NHL15.exe` in the launcher's install folder and press **PLAY**.

The install folder also needs, beside the exes (the release zip has all of these):
- `ffmpeg\ffmpeg.exe` - movies and EA Trax conversion (any recent FFmpeg build with the
  `mp3_mf` encoder and the `ebur128` / `alimiter` filters, e.g. BtbN's win64 LGPL build);
- `tools\ealayer3\ealayer3.exe` + `libmpg123.dll` - Ben Moench's EALayer3 encoder, used
  for the EA Trax songs. Without it the game runs; only the extra Trax songs are skipped.
- `SDL3.dll` (optional, the official x64 build from github.com/libsdl-org/SDL releases;
  the release zip ships 3.4.20). Without it controllers fall back to XInput + DualSense/DS4.
- `nhl_d3dcompiler_47.dll` - Microsoft's HLSL compiler, the Windows SDK's
  `Redist\D3D\x64\d3dcompiler_47.dll` renamed. The game loads it by full path so Proton
  (Steam Deck) uses it instead of its own vkd3d-shader compiler, which loses the jersey
  names and numbers (LOCAL_PATCHES #367). On Windows it is the same compiler as the system's.

For development:
- `tools\run_nhl15.ps1` boots `nhl\build\NHL15.exe` against a sandboxed VFS, with the
  environment defaults the game needs. Its header explains each variable.
- The exe also takes the decrypted ELF path as its first argument.

## Useful tools

| Script | What it does |
|---|---|
| `tools/nhl15_hooks.py` | Re-applies NHL 15's hooks to lifted code (`--check` reports only) |
| `tools/nhl15_league_hooks.py`, `nhl15_more_leagues_hooks.py` | NHL 15's league / team-pack hooks |
| `tools/nhl_pack_hooks.py` | Team packs: ice lines, ice ads and playoffs of a pack league |
| `tools/nhl_376_hooks.py` | Two-Line Pass and scorebug mods |
| `tools/team_pack_editor.html` | The Team Pack Editor. A release needs it at `tools\team_pack_editor.html`; the launcher opens it from there |
| `tools/nhl15_t32_patch.py` (+ `nhl15_t32_map.py`, `_dis`, `_align`, `_caves`, `_count`) | Rebuilds Puck Peak's NHL Legacy 32-team patch at NHL 15's addresses |
| `tools/nhl_ppu_flags.py` | Dead flag-write removal for lifted PPU code |
| `tools/nhl_spu_lift.py` / `nhl_spu_dual.py` | SPU lift and AVX2 twin generation |
| `tools/nhl_restore_preamble.py` | Restores the hand-written `ppu_recomp.h` preamble |
| `tools/nhl_t32_lift.py`, `nhl_t32_extract.py` | The 32-team lift and its function copies (#329) |
| `tools/nhl_t32_bagm.py` | Be a GM 32-team fixes in the function copies (run after the extract) |
| `tools/legacy2nhl15.py` (+ `rdb.py`, `nhl15_roster_layout.py`) | Converts an NHL Legacy roster to NHL 15 (the launcher has the same converter built in) |
| `tools/nhl_missing_render.py`, `nhl_helmet_logos.py` | Mod checks: art a roster names that no archive has; helmet logos for a mod's jerseys |
| `tools/nhl_t32_schedules.py`, `nhl_t32_ahl_schedules.py`, `nhl_t32_sched_inc.py` | Fetch the real NHL / AHL calendars into `nhl/t32/*.json` and turn them into `nhl/port/nhl_t32_sched.inc` (both already in the repo) |
| `tools/nhl_teampack_logos.py` | Team packs: one image per team -> the game's five logo files ([docs/TEAMPACKS.md](docs/TEAMPACKS.md)) |
| `tools/run_nhl15.ps1` | Dev boot with logs |
| `tools/prof_hot.ps1`, `prof_agg.ps1`, `nhl_order.py` | Profiling helpers |
| `tools/deck_profmatch.sh` | Records a match profile on a Steam Deck over SSH (fill in your own host) |
| `tools/eb_extract.py`, `vp6carve.py`, `refpack.py` | Readers for the game's archive, movie and compression formats |
