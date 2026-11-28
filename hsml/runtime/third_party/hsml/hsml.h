// HSML: code mod loader API for static recompiles (Hookshot, Longshot, Triforce, ...; C, versioned). The loader is
// bin\dbghelp.dll (the port's exe imports dbghelp, so Windows loads it at start; every dbghelp function is passed on
// to System32\dbghelp.dll). It reads the f_<guest addr> symbols of the exe once and loads each
// <game>\mods\<name>\hsml\*.dll and ...\hookshot\*.dll (folders starting with - or _ are off), then calls the DLL's
// export
//     extern "C" __declspec(dllexport) int HsmlInit(const HsmlApi* api, const char* modDir);   // 0 = not installed
// Guest functions are `u64 f(Ctx* rcx)` (x0.. at ctx+0, lr +0xf0, sp +0xf8); guest memory at host = guest + memBase.
#pragma once
#include <stdint.h>

#define HSML_VERSION 1

typedef struct HsmlApi {
    uint32_t version;   // HSML_VERSION of the loader; a mod checks >= what it needs
    uint32_t size;      // sizeof(HsmlApi) of the loader
    uint64_t memBase;   // host = guest + memBase
    uint64_t mainBase;  // guest address of the game's main module
    const char* gameDir;   // <game>: the exe's folder, or the one above it when the exe is in bin\ (Hookshot, Triforce)
    // host address of f_<guest>, 0 if this build of the game has no such function
    uint64_t (*HostOf)(uint64_t guest);
    // detour f_<guest> to `detour` (same signature); returns what the detour calls to go on (the original, or the
    // detour of a mod that hooked it before), 0 on failure. Several mods may hook one function: the last one runs first
    void* (*Hook)(const char* mod, uint64_t guest, void* detour);
    // line in <game>\hsml.log
    void (*Log)(const char* mod, const char* text);
    // the exe's own functions and data by symbol name (hos_*, rx_*, ...: the port's runtime), 0 if not there.
    // Not a stable interface: a port may rename or change them in any update, and forks differ
    uint64_t (*HostSym)(const char* name);
    // like Hook, for a host function (an address from HostSym); its prologue must be push / mov / sub rsp
    void* (*HookHost)(const char* mod, uint64_t host, void* detour);
} HsmlApi;

typedef int (*HsmlInitFn)(const HsmlApi* api, const char* modDir);
