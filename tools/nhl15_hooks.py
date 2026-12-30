"""Re-applies NHL 15's hand hooks to freshly lifted code in nhl/port/recompiled.

nhl_hooks.py's table names Legacy's functions; NHL 15's lift has its own addresses. This
script carries the NHL 15 hooks, using nhl_hooks.apply_hook (idempotent, marker-checked).

    python -I nhl15_hooks.py            apply missing hooks
    python -I nhl15_hooks.py --check    report only; exit 1 if any hook is missing

Hooks:
  SKIPINTRO   func_00FE14FC (FlowBoot::Start, Legacy func_00FB4804): NHL_SKIP_INTRO switch,
              beq at 0x00FE152C always taken (no autosave notice). The quick-boot byte
              0x0225B530 is cleared in boot_main.cpp (LOCAL_PATCHES #297).
  PRESSSTART  func_01633520 entry (RefPack decoder, Legacy func_016040E0) ->
              nhl15_refpack_press (nhl_hle.cpp) = Legacy's REFPACK since #361: with skip-intro
              on, the Press Start screen's script (03_pressstart.big part 0, 0x4BE1 bytes on
              NHL 15) presses Start by itself (#297b); streams whose source overlaps their
              output (mod logos, #238) are decoded on the host.
  HEAPSLACK   func_00CC9ADC entry (Legacy func_00C9DEC8) -> nhl_heap_slack: pads large
              allocations against the game's logo overrun (#237, #361).
  STEPS       func_014F6C34 entry (Legacy func_014C80F4): counts sim steps for the frame
              pacing gate and [HZ] (#269, #361).
  SAVEBACK    func_00FE9720 entry (Legacy func_00FBBF18): back out of the save list without
              the failed-load dialog (#296, #361).
  VP6BRIDGE   func_00DA5DF0 exit (loc_00DA5FC0; Legacy func_00D79E90, same 158 lifted lines) ->
              nhl_vp6_publish (nhl_vp6_bridge.cpp): ffmpeg-decoded movie frame over the
              guest's planes (LOCAL_PATCHES #358).
  NOCROWD     func_01597FEC / func_01492550 entry (Legacy func_0156905C / func_0145AD30):
              NHL_NO_CROWD switch, the launcher's "No crowd" (LOCAL_PATCHES #294, #359).
  EDGE        SPU program 01E04D80 (Legacy 01DBF980): Edge recon + NHL_EDGE_NATIVE, the
              launcher's "Fast player geometry" (LOCAL_PATCHES #292, #359). See apply_edge.
  EAL3 / EAL3H / CMDSCAN / DMALOOP   Legacy's native audio decode, command-table scan and DMA
              helper loop on NHL 15's SPU images (LOCAL_PATCHES #360). See apply_speed.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nhl_hooks  # noqa: E402
from nhl_hooks import apply_hook  # noqa: E402

HOOKS = [
    {
        "name": "SKIPINTRO",
        "marker": "[NHL-SKIPINTRO]",
        "func": "void func_00FE14FC(ppu_context* ctx) {",
        "before_func": 'extern "C" int nhl_skip_intro(void);   /* [NHL-SKIPINTRO] */',
        "edits": [
            ("ctx->gpr[3] = vm_read8(ctx->gpr[3] + 0x63);",
             "        if (nhl_skip_intro()) goto loc_00FE1550;   /* [NHL-SKIPINTRO] hand-added: FlowBoot::Start's beq always taken (step 2, no autosave notice), Puck Peak's intro skip, LOCAL_PATCHES #297 */"),
        ],
    },
    {
        "name": "PRESSSTART",
        "marker": "[NHL-PRESSSTART]",
        "func": "void func_01633520(ppu_context* ctx) {",
        "before_func": 'extern "C" int nhl15_refpack_press(ppu_context* ctx);   /* [NHL-PRESSSTART] */',
        "edits": [
            ("void func_01633520(ppu_context* ctx) {",
             "        if (nhl15_refpack_press(ctx)) return;   /* [NHL-PRESSSTART] hand-added: skip-intro Press Start script unpacked on the host and patched, LOCAL_PATCHES #297b */"),
        ],
    },
    {
        "name": "VP6BRIDGE",
        "marker": "[NHL-VP6BRIDGE]",
        "func": "void func_00DA5DF0(ppu_context* ctx) {",
        "before_func": 'extern "C" void nhl_vp6_publish(uint32_t, uint32_t, uint32_t);   /* [NHL-VP6BRIDGE] */',
        "edits": [
            ("void func_00DA5DF0(ppu_context* ctx) {",
             "        const uint32_t _nhl_desc = (uint32_t)ctx->gpr[9], _nhl_w = (uint32_t)ctx->gpr[6], _nhl_h = (uint32_t)ctx->gpr[7];   /* [NHL-VP6BRIDGE] hand-added */"),
            ("loc_00DA5FC0:",
             "        nhl_vp6_publish(_nhl_desc, _nhl_w, _nhl_h);   /* [NHL-VP6BRIDGE] hand-added: host-decoded frame over the guest's, LOCAL_PATCHES #358 */"),
        ],
    },
    {
        # Legacy func_00C9DEC8 (core allocator; identical lifted body, LOCAL_PATCHES #361)
        "name": "HEAPSLACK",
        "marker": "[NHL-HEAPSLACK]",
        "func": "void func_00CC9ADC(ppu_context* ctx) {",
        "before_func": 'extern "C" void nhl_heap_slack(ppu_context* ctx);   /* [NHL-HEAPSLACK] */',
        "edits": [
            ("void func_00CC9ADC(ppu_context* ctx) {",
             "        nhl_heap_slack(ctx);   /* [NHL-HEAPSLACK] hand-added: pad large requests (r4 = size), LOCAL_PATCHES #237 / #361 */"),
        ],
    },
    {
        # Legacy func_014C80F4 (end of one sim step; identical lifted body, #361)
        "name": "STEPS",
        "marker": "[NHL-STEPS]",
        "func": "void func_014F6C34(ppu_context* ctx) {",
        "before_func": 'extern "C" volatile long long g_game_steps;   /* [NHL-STEPS] */',
        "edits": [
            ("void func_014F6C34(ppu_context* ctx) {",
             "        __atomic_fetch_add(&g_game_steps, 1, __ATOMIC_RELAXED);   /* [NHL-STEPS] hand-added: end of one sim step (frame pacing #340 / #350, [HZ]), LOCAL_PATCHES #269 / #361 */"),
        ],
    },
    {
        # Legacy func_00FBBF18 (save-list result; identical lifted body, #361)
        "name": "SAVEBACK",
        "marker": "[NHL-SAVEBACK]",
        "func": "void func_00FE9720(ppu_context* ctx) {",
        "before_func": 'extern "C" int cellSaveData_take_list_back(void);   /* [NHL-SAVEBACK] */',
        "edits": [
            ("void func_00FE9720(ppu_context* ctx) {",
             "        if (cellSaveData_take_list_back() && (int32_t)vm_read32(ctx->gpr[3] + 0x28) == 1) { vm_write32(vm_read32(vm_read32(ctx->gpr[3] + 0x18) + 0x4C) + 0x10, 1); vm_write32(ctx->gpr[3] + 0x20, 1); return; }   /* [NHL-SAVEBACK] hand-added: backed out of the save list: answer Cancel (button 1) to the failed-load dialog without opening it, LOCAL_PATCHES #296 / #361 */"),
        ],
    },
    {
        # Legacy func_0156905C ("startcrowdculling"): same 70 lifted lines but the global addresses
        "name": "NOCROWD-CULL",
        "marker": "[NHL-NOCROWD]",
        "func": "void func_01597FEC(ppu_context* ctx) {",
        "before_func": 'extern "C" int nhl_no_crowd(int);   /* [NHL-NOCROWD] */',
        "edits": [
            ("void func_01597FEC(ppu_context* ctx) {",
             "        if (nhl_no_crowd(1)) return;   /* [NHL-NOCROWD] hand-added: no cull job, zero visible fans, LOCAL_PATCHES #294 / #359 */"),
        ],
    },
    {
        # Legacy func_0145AD30 (UpdateCrowdJob body): same 35 lifted lines but the global addresses
        "name": "NOCROWD-ANIM",
        "marker": "[NHL-NOCROWD]",
        "func": "void func_01492550(ppu_context* ctx) {",
        "before_func": 'extern "C" int nhl_no_crowd(int);   /* [NHL-NOCROWD] */',
        "edits": [
            ("void func_01492550(ppu_context* ctx) {",
             "        if (nhl_no_crowd(2) && !vm_read32(0x0248A554u)) return;   /* [NHL-NOCROWD] #406c: not during a cross-fade. hand-added: crowd rigs stop animating, LOCAL_PATCHES #294 / #359 */"),
        ],
    },
]


def apply_edge(check_only):
    """EDGE (LOCAL_PATCHES #359): Legacy's Edge Geometry hooks (nhl_hooks.EDGE_HOOKS: recon marks,
    NHL_EDGE_SKIP, NHL_EDGE_NATIVE = the launcher's "Fast player geometry") on NHL 15's copy of the
    job, SPU program 01E04D80 (Legacy 01DBF980: same 719 functions; the lifted text differs only in
    four immediates of the entry stub, functions 0x80 / 0x84)."""
    nhl_hooks.EDGE_FILE = os.path.join(HERE, "..", "nhl", "port", "spu", "nhl_prog_01E04D80", "spu_recomp.c")
    nhl_hooks.EDGE_FUNC = "void nhl_prog_01E04D80_spu_func_%08X(spu_context* ctx) {"
    return nhl_hooks.apply_edge_hooks(check_only)


SPU = os.path.join(HERE, "..", "nhl", "port", "spu")
# EALayer3 decoder job (LOCAL_PATCHES #305 / #306 / #314, #360): Legacy 01DE9800 = NHL 15 01E2EC00,
# same code (the lift only splits one more function, 0x3E0C); hooks at the same offsets.
EAL3_FILE = os.path.join(SPU, "nhl_job_01E2EC00", "spu_recomp.c")
EAL3_FUNC = "void nhl_job_01E2EC00_spu_func_%08X(spu_context* ctx) {"
# Command dispatch table scan (#307, #360): Legacy 01DB3300 = NHL 15 01DF8700, the scan loop
# 0x38 earlier (0xB36C -> 0xB334, 0xB348 -> 0xB310); nhl_cmdscan.c's r78 constant is at 0xC4C0.
CMDSCAN_FILE = os.path.join(SPU, "nhl_prog_01DF8700", "spu_recomp.c")
CMDSCAN_FUNC = "void nhl_prog_01DF8700_spu_func_%08X(spu_context* ctx) {"
CMDSCAN_HOOKS = {0xB334: "<pre>nhl_cmdscan((void*)ctx, ctx->ls, 0);", 0xB310: "nhl_cmdscan((void*)ctx, ctx->ls, 1);"}


def apply_speed(check_only):
    """Legacy's always-on SPU speedups (#360): native EALayer3 audio decode, the native command-table
    scan and the native DMA helper loop (#309; x360/dmahelper_scan.py finds its 68 copies in NHL 15's
    EBOOT as it does in Legacy's)."""
    h = nhl_hooks
    return all([
        h.apply_spu_hooks("EAL3", EAL3_FILE, EAL3_FUNC, h.EAL3_MARKER, h.EAL3_HOOKS, h.EAL3_DECLS, check_only),
        h.apply_spu_hooks("EAL3H", EAL3_FILE, EAL3_FUNC, h.EAL3H_MARKER, h.EAL3H_HOOKS, h.EAL3H_DECLS, check_only),
        h.apply_spu_hooks("CMDSCAN", CMDSCAN_FILE, CMDSCAN_FUNC, h.CMDSCAN_MARKER, CMDSCAN_HOOKS, h.CMDSCAN_DECLS, check_only),
        h.apply_dmaloop_hooks(check_only),
    ])


def main():
    check_only = "--check" in sys.argv
    ok = all([apply_hook(h, check_only) for h in HOOKS] + [apply_edge(check_only), apply_speed(check_only)])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
