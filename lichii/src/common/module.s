// Common start of a suite module (Rupee, Edge). HUD of Time keeps its own,
// in-game-verified copy of the same logic in src/time/probe.s.
//
// A module is a freestanding NSO: no imports, no relocations. It never writes to
// the game's code. At load, rtld calls `initialize` (DT_INIT). That finds main,
// checks that this mod's own hook words are present, and only then publishes its
// handler addresses into the mod's registered slots. Until a slot is non-zero the
// bridge in main behaves exactly like the original instruction.
//
// DATA_PAGE (set by build.py) is the module's data page:
//   +0x100  main base address        +0x108.. module-specific state
// Hook signatures, slot addresses and main layout constants are .equ values
// generated from registry/memory_registry.json.

// Call / jump to a main function. Clobbers x16, x17 only (the AAPCS scratch pair).
.macro mcall address
    adrp x16, DATA_PAGE
    ldr x16, [x16, #0x100]
    movz x17, #(\address & 0xffff)
    movk x17, #(\address >> 16), lsl #16
    add x16, x16, x17
    blr x16
.endm

.macro mjump address
    adrp x16, DATA_PAGE
    ldr x16, [x16, #0x100]
    movz x17, #(\address & 0xffff)
    movk x17, #(\address >> 16), lsl #16
    add x16, x16, x17
    br x16
.endm

// xreg = 64-bit value stored at main + address. Clobbers x16.
.macro mload xreg, address
    adrp x16, DATA_PAGE
    ldr x16, [x16, #0x100]
    movz \xreg, #(\address & 0xffff)
    movk \xreg, #(\address >> 16), lsl #16
    ldr \xreg, [x16, \xreg]
.endm

// wreg = 32-bit value stored at main + address (xreg is the same register).
.macro mload32 wreg, xreg, address
    adrp x16, DATA_PAGE
    ldr x16, [x16, #0x100]
    movz \xreg, #(\address & 0xffff)
    movk \xreg, #(\address >> 16), lsl #16
    ldr \wreg, [x16, \xreg]
.endm

    ret
    .word 0x1000                      // MOD0 pointer, fixed up by the builder
    .space 24

initialize:
    stp x29, x30, [sp, #-0x50]!
    mov x29, sp
    adr x2, initialize
    mov w9, #96                       // mappings to walk down; main is below us
find_main:
    add x0, sp, #0x10                 // MemoryInfo, 0x28 bytes
    mov x1, xzr
    svc #6                            // QueryMemory(x0 = info, x2 = address)
    cbnz w0, init_failed
    ldp x8, x10, [sp, #0x10]          // mapping start and length
    ldr w11, [sp, #0x28]              // permission
    cmp w11, #5                       // readable and executable
    b.ne previous_mapping
    movz w11, #MAIN_TEXT_SPAN_LO
    movk w11, #MAIN_TEXT_SPAN_HI, lsl #16
    cmp x10, x11
    b.lo previous_mapping
    ldr w10, [x8, #4]
    movz w11, #MAIN_MOD0_LO
    movk w11, #MAIN_MOD0_HI, lsl #16  // the registered main's MOD0 offset
    cmp w10, w11
    b.eq main_found
previous_mapping:
    cbz x8, init_failed
    sub x2, x8, #1
    subs w9, w9, #1
    b.ne find_main
    b init_failed
main_found:
    adrp x10, DATA_PAGE
    str x8, [x10, #0x100]
    b module_init                     // x8 = main base; ends at init_log or init_failed

init_failed:
    adr x0, init_failed_text
    adr x1, init_failed_end
// init_log(x0 = text start, x1 = text end), then return to rtld.
init_log:
    sub x1, x1, x0
    svc #0x27                         // OutputDebugString
    ldp x29, x30, [sp], #0x50
    ret

// if [main + address] != word: init_failed. x8 = main base; clobbers w10, w11.
.macro need_word lo, hi, siglo, sighi
    movz w10, #\lo
    movk w10, #\hi, lsl #16
    ldr w10, [x8, x10]
    movz w11, #\siglo
    movk w11, #\sighi, lsl #16
    cmp w10, w11
    b.ne init_failed
.endm

// x10 = main + slot address; init_failed unless it is still zero. Clobbers x11.
.macro slot_addr lo, hi
    movz w10, #\lo
    movk w10, #\hi, lsl #16
    add x10, x8, x10
    ldr x11, [x10]
    cbnz x11, init_failed
.endm
