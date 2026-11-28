# Hooks — HUD of Time

Where the mod attaches to the game. Addresses are offsets into the game's `main` executable
(title 0400486024DEC000, update v131072, Build ID E0F3CCFAF50065AE4EA01EB5AEB13B1A45DA3348).
On the PC recompilations a main offset `X` is the guest function `f_<0x80020000 + X>` (e.g. 0x340A498 → `f_8342A498`).

## Lichii edition — IPS records of the published packages

Every record the published IPS writes. Hook sites get a branch into a bridge in main's code cave; the bridge jumps
through a pointer slot that the mod's `subsdk` module fills at start-up (so the patch is inert without the module).

### `hud_of_time_v13_-_12_hour.zip`

| Main offset | Bytes | Registry note |
|---|---|---|
| 0x43A4E8 | 4 |  |
| 0x340A598 | 4 |  |
| 0x3C46800 | 40 |  |
| 0x3C46828 | 24 |  |

### `hud_of_time_v13_-_24_hour.zip`

| Main offset | Bytes | Registry note |
|---|---|---|
| 0x43A4E8 | 4 |  |
| 0x340A598 | 4 |  |
| 0x3C46800 | 40 |  |
| 0x3C46828 | 24 |  |

## HSML edition — hook sites (compiled into the DLL)

Kinds: `call` = the call instruction at `at` (to `target`) is redirected to the host function;
`entry` = a hook on a function's first instruction; `guard`/`callee` see the site file's `about`.

### `time.json` — HUD of Time

> Lichii registry mods.time: UI manager update 0x340A498 (bl 0x444E60, the native call first, then the clock) and the layout builder call 0x43A3E8 (bl 0x43A6F0, given a cloned PlayerStatus_00 descriptor). The clock plate's records are made at build time from the player's own PaNumDisplay_00.buil (nx2/hhs_gen_time.py).

| id | kind | at | target | host function |
|---|---|---|---|---|
| ui-update | call | 0x340A498 | 0x444E60 | `hhs_time_ui` |
| layout | call | 0x43A3E8 | 0x43A6F0 | `hhs_time_layout` |
