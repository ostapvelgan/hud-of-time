# Porting to another recompilation or emulator

The existing Lichii and Longshot releases have reduced active maintenance. Community ports are welcome;
PixelSage does not promise compatibility with future recompilations or HSML versions.

## 1. Emulators that run the Switch executable (Eden-family, etc.)
The Lichii ZIP is a standard ExeFS mod (`exefs/<BuildID>.ips` + `exefs/subsdkN`). Any emulator that loads IPS32 patches
and extra `subsdk` modules for title 0400486024DEC000, update v131072 may work unchanged. Check `subsdk` slot clashes with
other mods (`lichii/registry/memory_registry.json` lists ours) and emulator built-in patches at the same addresses.

## 2. Recompilations that HSML supports (Longshot, Hookshot, likely other Hookshot-derived ports)
The HSML DLL needs from the port: `f_<guest address>` symbols (COFF table or `<exe>.map`), guest memory at
0x100000000000 with main at 0x80020000, and the a64 register context layout (x0.. at +0, lr +0xf0, sp +0xf8, v0.. +0x110).
If those hold, try the published DLL first. Check a port exe statically with `hsml/runtime/tests/verify_port_symbols.ps1`
(every hooked function exists and can take a 5-byte hook, every called function exists, caller filters still match).

## 3. Ports without HSML, or with a different host API
Keep the gameplay C (`hsml/src/mods/...`) unchanged and replace the adapter:
1. Implement what `hsml/runtime/include/hos.h` declares (guest call, guest memory, logging) for the port.
2. Implement hook installation for the sites in `hsml/runtime/gen/*_sites.c` (call-site redirects and function-entry hooks;
   caller filters compare the guest return address in x30).
3. Address mapping: main offset `X` ↔ guest `0x80020000 + X`. All addresses in `docs/HOOKS.md` are main offsets.
4. Mods that build data at start-up from the player's own RomFS (HUD of Time's clock plate) need a RomFS read API.

## 4. A different game update
Every address is tied to Build ID E0F3CCFAF50065AE4EA01EB5AEB13B1A45DA3348. A new update needs every hook site re-found;
the registry's `original` instruction words are the signatures to search for.

Please follow `CONTRIBUTING.md` (notices, credit request, no game data).
