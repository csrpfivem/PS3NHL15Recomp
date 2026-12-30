# NHL 15 Native

A native Windows port of **NHL 15** (PS3, US disc BLUS31436, update 1.01), built by
*static recompilation*: the game's PowerPC (PPU) and SPU code is translated ahead of time
into C/C++ and compiled into a normal x86-64 executable. It is not an emulator. The game's
own code runs natively, with Sony's system libraries replaced by host implementations
(HLE) and the RSX graphics chip replaced by a Direct3D 12 renderer.

> **This repository contains no game code or game data.** It contains the port's hand-written
> source (runtime, renderer, HLE, launcher, tools), the build scripts, and the research
> notes. You need **your own legal copy of the game** (disc ISO or extracted folder, plus
> the official 1.01 update) to produce a working build. See [BUILDING.md](BUILDING.md).

NHL 15 Native is the sister project of
[NHL Legacy Native](https://github.com/csrpfivem/PS3NHLLegacyRecomp): it was built from the
NHL Legacy port's code, so both games share the runtime, renderer, launcher and features.
Both are built on [ps3recomp](https://github.com/sp00nznet/ps3recomp) by sp00nznet
(Ned Heller), with many NHL-specific changes to its runtime, lifters and renderer (logged in
[docs/notes/LOCAL_PATCHES.md](docs/notes/LOCAL_PATCHES.md)).

Like NHL Legacy Native, this port was developed using Claude, by HeckYouMan.

Join our discord! https://discord.gg/UU9bpt4Qmx

---

## Features

### Playing
- **Full matches, menus, saves and rosters**, running natively on Windows 10/11 x64.
- **Steam Deck support** (via Proton): a full period at 60 fps and full game speed in our test (v1.1.0).
- **Movies**: the game's VP6 videos are decoded on the host through an FFmpeg bridge.
- **Mods and roster packs**: drop a mod's `.zip`, folder or file on the launcher.
  Mods are applied in priority order, so the game's files are never modified.
- **NHL Legacy rosters**: a mod's NHL Legacy roster is rebuilt as an NHL 15 roster when you
  press PLAY (teams, leagues, jerseys and gear mapped to NHL 15's).
- **Your own music**: playlists in the `music` folder appear in the game's Custom Audio
  screen (menu music, goal songs, goal horns...) through a native `cellSearch` /
  `cellMusicDecode2`, with an adjustable volume.
- **EA Trax**: up to 60 extra songs in Customize EA Sports Trax, with cover art and even
  loudness. The launcher rebuilds the music bank when you press PLAY.
- **Audio packs**: share playlists plus your Custom Audio choices as one `.nhlaudio` file;
  dropping one on the launcher installs it.
- **Controllers**: up to 7, all through SDL3 (Xbox, PS5 DualSense, PS4 DualShock 4, Switch
  Pro, DualShock 3 and generic pads), with light bars in the game's player colours. If SDL3
  can't load, an XInput + raw-HID path takes over; `PAD_LEGACY=1` forces it. Wine/Proton
  (Steam Deck) stays on XInput.
- **Keyboard**: WASD skates, arrows drive the d-pad, K/L/J/I are the face buttons.
- **Quit prompt** and **audio follows your output device** (both contributed to NHL Legacy
  Native by tanji).

### Teams, leagues and rosters (launcher **GAME PATCH** page)
- **More jersey slots**: rosters hold 10,000 jerseys instead of 749. Normal rosters stay normal
  size (they still work on RPCS3 and a PS3).
- **Two-Line Pass** rule: EA's hidden setting is back on the Rules page (off by default)
- **Scorebug mods** can show shots and scorers and set their own hide area: [docs/SCOREBUG_MODS.md](docs/SCOREBUG_MODS.md)
- **32 teams**: Puck Peak's 32-team patch for NHL Legacy, rebuilt for NHL 15's code
  (`tools/nhl15_t32_patch.py`). Seattle and Vegas play in Season and Be a GM, with the real NHL
  and AHL calendar of a season you choose (2021-22 to 2026-27). Your roster is converted as it
  loads. NHL 15 has no spare team slots, so the All-Star teams use the Top Prospects slots.
- **Stock team names**: gives a custom roster's teams the game's own names back, so they show
  in game.
- **New leagues and teams for modders**: league ids 22-31 are free.
  - A **team pack** mod adds a league and its teams from a text file, with its own players
    and logos.
  - **Team Pack Editor**: a page that makes a pack without writing any files by hand
    (`tools/team_pack_editor.html`, or *Make a team pack* in the launcher's MODS): teams,
    colours, logos, arena, ice, schedule, playoffs, players with their ratings, faces and
    gear. *Save pack* gives a `.zip` to drop on the launcher.
  - Pack leagues play in Play Now and in **Season**: generated schedule, conferences and
    divisions, standings, playoffs.
  - Teams need no borrowed club: a team with only a colour gets plain uniforms, helmets,
    gloves and placeholder logos.
  - The examples are a 23-club KHL and an invented 16-club league in
    [examples/teampacks](examples/teampacks/); the guide is
    [docs/TEAMPACKS.md](docs/TEAMPACKS.md).

### Graphics options (beyond the PS3)
| Option | Choices |
|---|---|
| Render resolution | Native (your screen), 720p (PS3), 1.5x, and lower options for weak GPUs |
| Anti-aliasing (MSAA) | Off, 2x (PS3), 4x, 8x |
| Texture filtering | Off (PS3), 2x to 16x anisotropic |
| Shadow quality | PS3, High (2x), Ultra (4x) shadow maps |
| Lighting and effects | PS3 (half/quarter-res), High, Full-resolution glow/DOF/player lighting |
| Ice light on players | On (as the PS3), or off for flatter jerseys |
| Display | Fullscreen/window (F11), variable refresh rate (FreeSync/G-SYNC), 60 fps menus and cutscenes |

### Performance options
- **Presets**: *Default quality* and *Low-end PC* (30 fps cap, 720p, light settings).
- **Shader preloading** (v1.1.0): the first start prepares the shaders a normal session needs
  (about 15 s on a fast PC, 20 to 70 s on a Steam Deck), with a progress bar. The repository lists
  fingerprints only; the shaders come from the player's own copy.
- **Frame cap at 30** and **No crowd**, both for slow CPUs.
- **Skip repeated frames**: draws only when the game's main loop has produced a new update. On very
  slow PCs that can be a few pictures a second, so it is no longer part of the Low-end preset
  (v1.1.0); try the 30 cap first.

### Game options
- **Skip the intro**: goes straight to the main menu (ported from Puck Peak's RPCS3 patch for
  NHL Legacy). It is on the GAME PATCH page with the team and roster options.

### Launcher (`NHLLauncher.exe`)
- **Installer**: takes your disc (`.iso` or extracted folder) and the 1.01 update (`.pkg` or
  folder), then decrypts the EBOOT, extracts the files and builds the first-boot cache. No
  RPCS3 is needed.
- **Settings**: every option above, saved to `nhl_settings.ini`.
- **Mods**: install, enable or disable, and reorder mods.
- **Report a problem**: builds one zip with your note, your PC's specs, the settings, the
  last two game logs and any F9 frame captures. You choose where to send it.

### Under the hood
- **Whole-program static recompilation** of the PPU and of the SPU Job Manager kernels,
  programs and jobs.
- **Direct3D 12 RSX renderer**: it translates the game's vertex/fragment programs to HLSL,
  emulates the RSX surfaces, and adds native-resolution rendering and MSAA.
- **CPU performance work**:
  - (v1.1.0) guest registers kept as C locals, crowd and player geometry in native code, cheaper
    draw-call translation, inline vector code, optimised and paired SPU steps, and spin locks that
    give their core away (matches crawled on 1-2 core machines before);
  - profile-guided optimisation (PGO; NHL 15's own profile ships in `nhl/pgo/`);
  - x86-64-v3/FMA code generation;
  - dead-flag elimination on the lifted PPU code;
  - AVX-512 SPU code, plus an AVX2 copy that is picked at startup, so one exe runs on both
    kinds of CPU (including the Steam Deck);
  - a native SPU Edge geometry path;
  - native EALayer3 audio decoding stages, a native graphics command-table scan and a native
    DMA helper loop in place of the lifted SPU loops.
- **NHL 15 hooks**: NHL 15's code has its own addresses, so every NHL Legacy hook was matched
  to its NHL 15 twin and re-applied by NHL 15's own scripts (`tools/nhl15_*.py`).

---

## Requirements

**To play** (once built):
- Windows 10/11 x64, or Steam Deck / Linux via Proton.
- A CPU with AVX2 + FMA (x86-64-v3: Intel Haswell or AMD Zen and newer).
- A GPU with Direct3D 12.
- Your own copy of NHL 15 (US BLUS31436) and its official 1.01 update.
- `ffmpeg.exe` for the movies. The installer puts its path in `nhl_settings.ini`;
  the default is `ffmpeg\ffmpeg.exe`.

**To build**: see [BUILDING.md](BUILDING.md).

---

## Repository layout

```
ps3recomp/ps3recomp-master/   the ps3recomp toolkit (runtime, HLE libs, D3D12 RSX backend, lifters),
                              with this port's changes
nhl/port/                     the NHL project: CMake, boot/HLE glue, VP6 bridge, native Edge, SPU ISA pick
nhl/port/handwritten/         hand-written files copied into the lifted code (ppu_recomp.h preamble, nhl_tid.h)
nhl/launcher/                 NHLLauncher: installer, settings, mods, Legacy roster converter, bug report
                              (Dear ImGui + D3D11)
nhl/pgo/n15416.profdata       PGO profile used for release builds
nhl/t32/                      Puck Peak's 32-team patch words for Legacy (t32_patch.json), the NHL 15 version
                              (t32_patch_nhl15.json), and the NHL / AHL schedules built into the exe
nhl/extras/                   an RPCS3 patch for rosters with more than 749 jerseys
tools/                        port scripts: NHL 15 hooks, flag pass, SPU lift, 32-team lift, Legacy roster
                              converter, team-pack logos, run/profiling helpers
examples/teampacks/           team packs: the KHL (borrowed clubs) and an invented league (plain teams)
edge/                         research scripts and a C reference for the SPU Edge geometry jobs
docs/TEAMPACKS.md             how to make a team pack (new leagues and teams)
docs/notes/                   the full engineering log (see below)
```

Not included (you generate these yourself from your own copy of the game):
- `nhl/port/recompiled/`: the lifted PPU code;
- `nhl/port/nhl_t32_funcs.cpp`, `nhl/t32/baseline/`, `nhl/t32/patched/`: the 32-team lift;
- `nhl/port/spu/` and `nhl/port/spu_avx2/`: the lifted SPU code;
- any EBOOT, disc or update files.

---

## Research notes

| File | What it is |
|---|---|
| [docs/notes/LOCAL_PATCHES.md](docs/notes/LOCAL_PATCHES.md) | Every change made to ps3recomp and the lifted code, numbered (#1-#427), with the reason for each. #1-#350 are shared with NHL Legacy Native; the NHL 15 work follows |
| [docs/notes/NEXT_STEPS.md](docs/notes/NEXT_STEPS.md) | The NHL Legacy working log: every investigation, test run and result, in order |
| [docs/notes/FEASIBILITY.md](docs/notes/FEASIBILITY.md) | The first study of whether a static recomp was possible |
| [docs/notes/SPU_RECON.md](docs/notes/SPU_RECON.md) | How the game's SPU Job Manager, stage-0 loader and programs are laid out |
| [docs/notes/RESOLUTION_SCALING_PLAN.md](docs/notes/RESOLUTION_SCALING_PLAN.md) | The design of native-resolution rendering |

The notes are a raw engineering log, not polished documentation. Search them for a
`#number` from LOCAL_PATCHES to find the full story behind a change.

---

## Legal

This is an unofficial, non-commercial fan project. It is not affiliated with or endorsed
by Electronic Arts, the NHL, or Sony Interactive Entertainment. NHL 15 and all related
marks belong to their owners. No game code, assets or keys specific to the game are
included. You must own the game to use this.

`nhl/launcher/self_decrypt.cpp`, `ps3recomp/ps3recomp-master/libs/filesystem/edat.c` and
`ps3recomp/ps3recomp-master/runtime/ppu/sdata_decrypt.h` contain the generic, publicly
documented PS3 SELF/EDAT platform keys, as used by RPCS3 and other open-source PS3
tools. They are needed to decrypt your own copy at install time.

## License

The code written for this port is released under the [MIT License](LICENSE).
Third-party components keep their own licenses:
- **ps3recomp**: MIT, © Ned Heller / sp00nznet (`ps3recomp/ps3recomp-master/LICENSE`);
- **Puck Peak**'s 32-team patch (`nhl/t32/t32_patch.json`, `puckpeak_101_patch.yml`, and the
  NHL 15 version derived from it, `t32_patch_nhl15.json`): MIT (`nhl/t32/LICENSE-PuckPeak.txt`);
- the KHL example's player list (`examples/teampacks/.../khl_players.csv`): from Wikipedia,
  CC BY-SA 4.0;
- **Dear ImGui**: MIT;
- **miniz**: MIT;
- **Archivo** and **Big Shoulders Display** fonts: SIL Open Font License 1.1 (in `nhl/launcher/third_party/`);
- the libraries bundled inside ps3recomp's `third_party/`: see their headers.

## Credits

- **sp00nznet (Ned Heller)**: ps3recomp, the toolkit this port is built on.
- **Puck Peak**: the skip-intro patch and the 32-team patch (MIT), ported from RPCS3 patch
  form for NHL Legacy (github.com/MatusRiedl/nhl-legacy-pc-online-blueline).
- **tanji**: the quit confirmation, output-device routing and the system-cache fixes
  (contributed to NHL Legacy Native).
- Season calendars: the NHL's public schedule API and the AHL's HockeyTech feed
  (`tools/nhl_t32_schedules.py`, `nhl_t32_ahl_schedules.py`).
- **RPCS3 team**: the reference emulator and documentation, used throughout to compare behaviour.
