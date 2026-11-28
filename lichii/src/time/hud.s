// HUD preview. These offsets are for the v131072 executable and layout.
// Each of four process-lifetime slots holds one relocated UIL header copy.
// A slot is eight pages: 0 header, 1 pane records and state, 2 plate data,
// side table and icon picture records, 4-5 appended table arrays, 6 entries.
.equ CLONES_PAGE, DATA_PAGE + 0x1000
.equ CLONE_LIMIT, CLONES_PAGE + 0x20000
.equ CLONE_PANE, 0x000                // offsets in the second page of a slot
.equ CLONE_TEXT, 0x050
.equ CLONE_ICONS, 0x100               // up to 34 pane records of 0x44 bytes
.equ CLONE_GROUP, 0xa10
.equ CLONE_ROOT, 0xa60
.equ CLONE_ALL, 0xab0
.equ CLONE_STATE, 0xf00
.equ CLONE_SOURCE, 0xf20
.equ CLONE_PLATE, 0x200              // offsets in the third page of a slot
.equ CLONE_MATERIAL_SIDE, 0x700      // per-material side table (header +0x208)
.equ CLONE_ICON_PICTURES, 0x800      // 0x18-byte picture records, one per icon
.equ GROUP_INDEX, 33
.equ CLOCK_INDEX, GROUP_INDEX + 3
// SUN_PANES, MOON_PANES and the HUD_* geometry table addresses come from
// build_probe.py, which generates the table from hud_geometry.py.
.equ ICON_PANES, SUN_PANES + MOON_PANES
// log_words: 20-byte prefix, 9 bytes per word, newline; one side-table word per material.
.equ LOG_BUFFER, 0x200
.if 20 + 9 * (12 + 1 + ICON_PANES + 2) + 1 > LOG_BUFFER
.error "log_words buffer too small for the side table"
.endif
.equ PICTURE_PANES, ICON_PANES + 2
.equ TOTAL_PANES, CLOCK_INDEX + 1 + ICON_PANES
.equ ANCHOR, 3                      // N_ScaleL_00, the left HUD anchor

.macro call_main address
    movz w16, #(\address & 0xffff)
    movk w16, #(\address >> 16), lsl #16
    add x16, x19, x16
    blr x16
.endm

// Wrap the native layout builder. Its argument block is owned by the caller.
// Only the selected layout receives our cloned descriptor. The live archive
// and every existing definition in it are left alone.
.balign 4
construct_layout:
    stp x29, x30, [sp, #-0x60]!
    mov x29, sp
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    stp x23, x24, [sp, #0x30]
    stp x25, x26, [sp, #0x40]
    stp x27, x28, [sp, #0x50]
    mov x20, x0
    mov x21, x1
    mov x26, xzr
    adrp x8, DATA_PAGE
    ldr x19, [x8, #0x100]
    ldrb w8, [x20, #0x20]
    tbnz w8, #0, construct_native
    ldr x22, [x21]
    cbz x22, construct_native
    ldr w8, [x22]
    movz w9, #0x4955
    movk w9, #0x4c, lsl #16          // UIL\0
    cmp w8, w9
    b.ne construct_native
    ldr x8, [x22, #0x18]
    cmp x8, #0x10000                 // skip unrelocated data
    b.lo construct_native
    ldp x9, x10, [x8]
    adr x8, player_status_name
    ldp x11, x12, [x8]
    cmp x9, x11
    ccmp x10, x12, #0, eq
    b.ne construct_native
    ldr w8, [x22, #0x38]
    cmp w8, #GROUP_INDEX
    b.ne construct_native
    ldr w8, [x22, #0x58]
    cmp w8, #12
    b.ne construct_native
    ldr w8, [x22, #0x98]
    cmp w8, #2
    b.ne construct_native
    ldr w8, [x22, #0x78]
    cmp w8, #10
    b.ne construct_native
    ldr w8, [x22, #0x138]
    cmp w8, #36
    b.ne construct_native
    ldr w8, [x22, #0x1d0]
    ldr w9, [x22, #0x1d4]
    cmp w8, #9
    ccmp w9, #16, #0, eq
    b.ne construct_native
    ldr w8, [x22, #0x210]            // one 32-bit side entry per material
    ldr w9, [x22, #0x214]
    cmp w8, #12
    ccmp w9, #4, #0, eq
    b.ne construct_native
    ldr x8, [x22, #0x28]
    ldr x10, [x8, #13*8]             // P_PageIcon_00, an untextured picture
    ldr w11, [x10, #0x38]
    movz w9, #0x5089
    movk w9, #0x255, lsl #16
    cmp w11, w9
    b.ne construct_native
    ldr x24, [x8, #15*8]             // T_ShortCut_00 pane geometry
    ldr w8, [x24, #0x38]
    movz w9, #0x5109
    movk w9, #0x255, lsl #16
    cmp w8, w9
    b.ne construct_native
    ldr x8, [x22, #0x88]
    ldr x25, [x8]                    // T_ShortCut_00 text settings

    adrp x23, CLONES_PAGE
    adrp x9, CLONE_LIMIT
find_clone_slot:
    add x27, x23, #1, lsl #12
    add x8, x27, #CLONE_SOURCE
    ldaxr x10, [x8]
    cmp x10, x22
    b.eq use_cached_clone
    cbnz x10, next_clone_slot
    mov x10, #-1
    stxr w11, x10, [x8]
    cbnz w11, find_clone_slot
    b copy_layout
next_clone_slot:
    clrex
    add x23, x23, #8, lsl #12
    cmp x23, x9
    b.lo find_clone_slot
    b construct_native
use_cached_clone:
    clrex
    b build_cloned_layout

copy_layout:
    mov x0, x23
    mov x1, x22
    mov w2, #0x228
    call_main 0x3c42370
    add x0, x27, #CLONE_PANE
    mov x1, x24
    mov w2, #0x44
    call_main 0x3c42370
    add x0, x27, #CLONE_TEXT
    mov x1, x25
    mov w2, #0xa8
    call_main 0x3c42370
    add x0, x27, #CLONE_ROOT
    ldr x8, [x22, #0x28]
    ldr x1, [x8]
    mov w2, #0x44
    call_main 0x3c42370
    add x0, x27, #CLONE_ALL
    ldr x8, [x22, #0x28]
    ldr x1, [x8, #2*8]              // N_All_00 covers the whole PlayerStatus HUD
    mov w2, #0x44
    call_main 0x3c42370
    add x0, x27, #CLONE_GROUP
    ldr x8, [x22, #0x28]
    ldr x1, [x8, #ANCHOR*8]
    mov w2, #0x44
    call_main 0x3c42370
    mov w8, #TOTAL_PANES
    add x9, x27, #CLONE_ROOT
    str w8, [x9, #0x34]
    add x9, x27, #CLONE_ALL
    str w8, [x9, #0x34]
    add x9, x27, #CLONE_GROUP
    str w8, [x9, #0x34]            // right-side group and children form one contiguous subtree
    adrp x8, 0x5000
    ldr w2, [x8, #0x500]
    add x1, x8, #0x600
    add x0, x27, #1, lsl #12
    add x0, x0, #CLONE_PLATE
    call_main 0x3c42370
    // The plate's nested texture bindings are offsets in the build output.
    // Turn them into pointers in this slot's private copy before construction.
    add x9, x27, #1, lsl #12
    add x9, x9, #CLONE_PLATE
    adrp x8, 0x5000
    ldr w10, [x8, #0x504]
    add x8, x8, #0x508
relocate_plate:
    ldrh w11, [x8], #2
    ldr x12, [x9, x11]
    add x12, x12, x9
    str x12, [x9, x11]
    subs w10, w10, #1
    b.ne relocate_plate
    // Header +0x208 holds one 32-bit render-class slot per material. The game
    // sets every slot to -1 when it loads a layout and assigns each class
    // (untextured, text, textured) when the layout is built. The clone copies
    // the native slots and gives each appended material -1, so the builder
    // classifies the clock text, icons and plate exactly as it does its own.
    add x0, x27, #1, lsl #12
    add x0, x0, #CLONE_MATERIAL_SIDE
    ldr x1, [x22, #0x208]
    mov w2, #12 * 4
    call_main 0x3c42370
    add x8, x27, #1, lsl #12
    add x8, x8, #CLONE_MATERIAL_SIDE
    str x8, [x23, #0x208]
    mov w9, #1 + PICTURE_PANES
    mov w10, #-1
    add x11, x8, #12 * 4
unassigned_side:
    str w10, [x11], #4
    subs w9, w9, #1
    b.ne unassigned_side
    mov w8, #12 + 1 + PICTURE_PANES
    str w8, [x23, #0x210]

    add x24, x27, #CLONE_PANE
    adrp x8, HUD_PAGE
    add x8, x8, #HUD_TABLE_LO  // clock text: x, y, width, height, font size
    ldp w9, w10, [x8]
    str w9, [x24, #0x1c]
    str w10, [x24, #0x20]
    ldp w9, w10, [x8, #8]
    str w9, [x24, #0x2c]
    str w10, [x24, #0x30]
    mov w9, #GROUP_INDEX
    str w9, [x24, #0x28]
    mov w9, #CLOCK_INDEX + 1
    str w9, [x24, #0x34]
    mov w9, #12
    strh w9, [x24, #0x3c]           // new material slot
    mov w9, #2
    strh w9, [x24, #0x42]           // new native textbox slot
    add x25, x27, #CLONE_TEXT
    adr x9, normal_font
    str x9, [x25]
    adr x9, empty_clock
    str x9, [x25, #0x18]            // blank until the HUD gate is evaluated
    ldr w9, [x8, #0x10]
    stp w9, w9, [x25, #8]

    // Each appended entry supplies a name, hash and up to three record pointers.
    add x28, x27, #5, lsl #12        // entries, slot page 6
    adr x0, clock_group_name
    str x0, [x28]
    mov w1, #15
    call_main 0xe9f190
    add x8, x27, #CLONE_GROUP
    stp x0, x8, [x28, #8]
    add x28, x28, #40
    adr x0, clock_pane_name
    str x0, [x28]
    mov w1, #15
    call_main 0xe9f190              // native 64-bit pane hash
    stp x0, x24, [x28, #8]
    ldr x8, [x22, #0x48]
    ldr x8, [x8, #2*8]              // immutable native text material
    stp x8, x25, [x28, #24]

    mov w24, wzr
    add x25, x27, #CLONE_ICONS
    add x28, x28, #40
copy_picture_pane:
    mov x0, x25
    ldr x8, [x22, #0x28]
    ldr x1, [x8, #13*8]
    mov w2, #0x44
    call_main 0x3c42370
    adrp x8, HUD_PAGE
    add x8, x8, #HUD_PICTURES_LO
    add x8, x8, x24, lsl #4
    ldp w9, w10, [x8]
    stp w9, w10, [x25, #0x1c]
    ldp w9, w10, [x8, #8]
    stp w9, w10, [x25, #0x2c]
    adrp x8, HUD_PAGE
    add x8, x8, #HUD_ROTATIONS_LO
    ldr w9, [x8, x24, lsl #2]
    str w9, [x25, #0x18]             // native Z rotation, radians
    mov w9, #GROUP_INDEX
    str w9, [x25, #0x28]
    cmp w24, #ICON_PANES
    add w9, w24, #CLOCK_INDEX + 2
    add w10, w24, #GROUP_INDEX + 2 - ICON_PANES
    csel w9, w9, w10, lo
    str w9, [x25, #0x34]
    movz w9, #0x5089
    movz w10, #0x4899
    cmp w24, #ICON_PANES
    csel w9, w9, w10, lo
    movk w9, #0x255, lsl #16
    str w9, [x25, #0x38]            // build with native visibility defaults
    str wzr, [x25, #0x24]           // neutral pane alpha from PlayerStatus
    add w9, w24, #13
    strh w9, [x25, #0x3c]
    add w9, w24, #10
    strh w9, [x25, #0x42]
    mov w8, #12
    adrp x9, HUD_PAGE
    add x9, x9, #HUD_NAMES_LO
    umaddl x0, w24, w8, x9
    str x0, [x28]
    mov w1, #11
    call_main 0xe9f190
    stp x0, x25, [x28, #8]
    add x11, x27, #1, lsl #12
    cmp w24, #ICON_PANES
    b.hs use_plate_picture
    ldr x8, [x22, #0x48]
    ldr x9, [x22, #0x68]
    ldr x8, [x8]                    // untextured picture material
    ldr x9, [x9]
    add x11, x11, #CLONE_ICON_PICTURES
    mov w10, #0x18
    umaddl x11, w24, w10, x11
    ldp x12, x13, [x9]
    stp x12, x13, [x11]
    add w10, w24, #13
    str x10, [x11, #0x10]           // per-picture native material binding
    mov x9, x11
    b finish_picture
use_plate_picture:
    add x11, x11, #CLONE_PLATE
    sub w10, w24, #ICON_PANES
    mov w9, #0x1f0
    umaddl x8, w10, w9, x11
    add x9, x8, #0x78
finish_picture:
    stp x8, x9, [x28, #24]
    add x25, x25, #0x44
    add x28, x28, #40
    add w24, w24, #1
    cmp w24, #PICTURE_PANES
    b.lo copy_picture_pane

    add x3, x27, #5, lsl #12         // entries, slot page 6
    add x1, x23, #4, lsl #12         // appended arrays, slot pages 4-5
    add x0, x23, #0x20
    mov w2, #2 + PICTURE_PANES
    mov w4, #16
    bl append_layout_table
    // Move the plate ahead of the text and icon in the painter's order.
    add x8, x23, #0x20
    add x9, x8, #0x18
order_pane_column:
    ldr x10, [x8], #8
    add x10, x10, #(TOTAL_PANES - 2) * 8
    ldp x11, x12, [x10]
    mov w13, #ICON_PANES + 1
shift_foreground:
    ldr x14, [x10, #-8]!
    str x14, [x10, #16]
    subs w13, w13, #1
    b.ne shift_foreground
    stp x11, x12, [x10]
    cmp x8, x9
    b.lo order_pane_column
    ldr x8, [x23, #0x28]
    add x9, x27, #CLONE_ROOT
    str x9, [x8]
    add x9, x27, #CLONE_ALL
    str x9, [x8, #2*8]
    add x3, x3, #40                  // group only appears in the pane table
    add x0, x23, #0x40
    mov w2, #1 + PICTURE_PANES
    mov w4, #24
    bl append_layout_table
    add x0, x23, #0x80
    mov w2, #1
    mov w4, #32
    bl append_layout_table
    add x0, x23, #0x60
    add x3, x3, #40                  // skip the clock when appending picture records
    mov w2, #PICTURE_PANES
    bl append_layout_table
    // The two plate materials use the number display's shader definitions.
    ldr x8, [x23, #0x130]
    str x1, [x23, #0x130]
    mov w9, #36
copy_shaders:
    ldr x10, [x8], #8
    str x10, [x1], #8
    subs w9, w9, #1
    b.ne copy_shaders
    add x8, x27, #1, lsl #12
    add x8, x8, #CLONE_PLATE + 0x100
    add x9, x8, #0x1f0
    stp x8, x9, [x1]
    mov w8, #38
    str w8, [x23, #0x138]
    add x8, x27, #CLONE_SOURCE
    stlr x22, [x8]
    adr x0, pane_log
    adr x1, pane_log_end
    sub x1, x1, x0
    svc #0x27
    mov x26, #2                      // new clone: log its render classes
    b cloned_layout_ready
build_cloned_layout:
    mov x26, #1
cloned_layout_ready:
    str x23, [x21]
    add x8, x27, #CLONE_STATE
    stp xzr, xzr, [x8]
    mov w9, #-1
    str w9, [x8, #0x10]            // force a first visibility pass
construct_native:
    mov x0, x20
    mov x1, x21
    call_main 0x43a6f0
    cbz x26, construct_return
    str x22, [x21]
    cmp x26, #2
    b.ne construct_return
    ldr x0, [x23, #0x208]            // render classes the builder assigned
    ldr w1, [x23, #0x210]
    adr x2, side_label
    bl log_words
construct_return:
    ldp x27, x28, [sp, #0x50]
    ldp x25, x26, [sp, #0x40]
    ldp x23, x24, [sp, #0x30]
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp], #0x60
    ret

// x0 = table header, x1 = next storage, w2 = new count, x3 = entries,
// x4 = record field. Copy each original array, then append the new column.
append_layout_table:
    ldr w5, [x0, #0x18]
    mov x6, xzr
    mov x7, xzr
copy_column:
    ldr x8, [x0, x6]
    str x1, [x0, x6]
    mov w9, w5
copy_original_column:
    ldr x10, [x8], #8
    str x10, [x1], #8
    subs w9, w9, #1
    b.ne copy_original_column
    add x8, x3, x7
    mov w9, w2
copy_new_column:
    ldr x10, [x8], #40
    str x10, [x1], #8
    subs w9, w9, #1
    b.ne copy_new_column
    cmp x6, #0
    mov x7, #8
    csel x7, x4, x7, eq
    add x6, x6, #8
    cmp x6, #0x18
    b.lo copy_column
    add w5, w5, w2
    str w5, [x0, #0x18]
    ret

// Run every UI update so a menu or event can clear the clock immediately.
// The shared trace routine still samples approximately once a second.
update_clock:
    stp x29, x30, [sp, #-0x80]!
    mov x29, sp
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    stp x23, x24, [sp, #0x30]
    stp x25, x26, [sp, #0x40]
    stp x27, x28, [sp, #0x50]
    adrp x8, DATA_PAGE
    ldr x19, [x8, #0x100]
    movz w8, #0xe098
    movk w8, #0x4c7, lsl #16
    ldr x8, [x19, x8]
    ldr x0, [x8]
    cbz x0, clock_done
    // v1.2: Auto-Save and Current Location placement (Hyrule HUD Shared).
    // Runs before any clock early-out, independently of the Rupee mod.
    mov x20, x0
    bl notify_relocate
 .if NOTIFY_DIAG
    bl notify_diag
 .endif
    mov x0, x20
    movz w1, #0x1c3c
    movk w1, #0x5c7f, lsl #16
    call_main 0x837240
    cbz x0, clock_done
    ldr x8, [x0, #0x28]
    cbz x8, clock_done
    ldr x8, [x8, #0x80]
    cbz x8, clock_done
    ldr x20, [x8, #0xf8]
    adrp x9, CLONES_PAGE
    sub x9, x20, x9
    cmp x9, #32, lsl #12
    b.hs clock_done
    tst x9, #0x7fff
    b.ne clock_done
    ldrh w9, [x8, #0x13c]
    cmp w9, #TOTAL_PANES
    b.ne clock_done
    ldr x21, [x8, #0x100]
    cbz x21, clock_done
    add x8, x21, #ANCHOR * 0xb0
    add x21, x21, #1, lsl #12
    add x21, x21, #CLOCK_INDEX * 0xb0 - 0x1000
    sub x0, x21, #3 * 0xb0         // our group
    ldp w9, w10, [x8, #0x6c]
    // Auto-placement uses the registered Rupee handshake slot: an Always-On
    // Rupee Counter module (either variant) publishes its handler there once at
    // load, so the answer does not change during menus, shops or transitions and
    // does not depend on where that mod's code lives.
    // Slot empty -> move this entire Timekeeper group down by 110 design
    // units, to the same vertical centre as the Rupee counter.
    movz w13, #SLOT_RUPEE_SCHED_LO
    movk w13, #SLOT_RUPEE_SCHED_HI, lsl #16
    ldr x13, [x19, x13]
    cbnz x13, clock_stacked
    movz w13, #0x0000
    movk w13, #0xc2dc, lsl #16   // -110.0f (Y increases upward)
    fmov s1, w10
    fmov s2, w13
    fadd s1, s1, s2
    fmov w10, s1
clock_stacked:
    ldp w11, w12, [x0, #0x6c]
    cmp w9, w11
    ccmp w10, w12, #0, eq
    b.eq anchor_set
    fmov s0, w9
    fmov s1, w10
    call_main 0x20a3e0             // follow the current native left anchor
anchor_set:
    ldr x8, [x21, #8]
    cbz x8, clock_done
    ldr x22, [x8, #8]
    cbz x22, clock_done
    adr x23, empty_clock
    mov w24, #0
    mov w26, #0
    bl hud_gate
    cbz w0, write_clock
    movz w8, #0xeab0
    movk w8, #0x4e7, lsl #16
    ldr x8, [x19, x8]
    cbz x8, write_clock
    ldr x0, [x8, #0x578]
    cbz x0, write_clock
    mov x27, x0
    ldr x8, [x0]
    ldr x8, [x8, #0x30]
    blr x8
    movz w8, #0x5180
    movk w8, #1, lsl #16
    sdiv w9, w0, w8
    msub w9, w9, w8, w0
    add w10, w9, w8
    cmp w9, #0
    csel w9, w10, w9, lt
    mov w8, #60
    udiv w9, w9, w8
    mov w8, #12
    adrp x23, 0x1000
    add x23, x23, #0x100
    umaddl x23, w9, w8, x23
 .if CLOCK_24H
    // Fixed-width 24-hour strings are "00:00" through "23:59".
    mov w24, #5
 .else
    ldrb w8, [x23, #1]
    cmp w8, #':'
    mov w8, #7
    cinc w24, w8, ne
 .endif
    mov x0, x27
    ldr x8, [x0]
    ldr x8, [x8, #0x38]             // native phase enum, separate from time formatting
    blr x8
    cmp w0, #1
    add w8, w0, #1                 // 0 = hidden, 1 = day, 2 = night
    mov w9, #3                     // unfamiliar phase still shows the time and plate
    csel w26, w8, w9, ls
write_clock:
    add x20, x20, #1, lsl #12
    add x20, x20, #CLONE_STATE
    ldp x8, x9, [x20]
    cmp x8, x22
    ccmp x9, x23, #0, eq
    b.eq update_icon
    mov x0, x21
    add x1, sp, #0x60
    mov x2, xzr
    str x23, [x1]
    stp w24, wzr, [x1, #8]
    mov x8, #-1
    str x8, [x1, #0x10]
    call_main 0x439520
    stp x22, x23, [x20]
update_icon:
    ldr w8, [x20, #0x10]
    cmp w8, w26
    b.eq clock_done
    str w26, [x20, #0x10]
    add x25, x21, #0xb0
    mov w28, wzr
set_icon_visibility:
    cmp w28, #SUN_PANES
    mov w8, #1
    cinc w8, w8, hs
    cmp w8, w26
    cset w1, eq
    cmp w26, #0
    cset w9, ne
    cmp w28, #ICON_PANES
    csel w1, w1, w9, lo
    mov x0, x25
    call_main 0x20aea0
    add x25, x25, #0xb0
    add w28, w28, #1
    cmp w28, #ICON_PANES
    sub x8, x21, #2 * 0xb0
    csel x25, x8, x25, eq           // plate panes come immediately before the clock
    cmp w28, #PICTURE_PANES
    b.lo set_icon_visibility
    adr x0, icon_log_hidden
    adr x8, icon_log_day
    adr x9, icon_log_night
    cmp w26, #1
    csel x0, x8, x0, eq
    cmp w26, #2
    csel x0, x9, x0, eq
    mov w1, #24
    svc #0x27
clock_done:
    ldp x27, x28, [sp, #0x50]
    ldp x25, x26, [sp, #0x40]
    ldp x23, x24, [sp, #0x30]
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp], #0x80
    b update

 .if NOTIFY_DIAG
// Test-round only: while Location_00 is open, every ~2 s log the T_Small_00 pane
// record and its text object, to identify the measured text width. Reads only.
// x20 = UI screen manager, x19 = main base.
notify_diag:
    stp x29, x30, [sp, #-0x20]!
    mov x29, sp
    stp x21, x22, [sp, #0x10]
    adrp x9, DATA_PAGE
    mrs x10, cntpct_el0
    ldr x11, [x9, #0x110]
    cmp x10, x11
    b.lo nd_done
    mrs x11, cntfrq_el0
    add x10, x10, x11, lsl #1
    str x10, [x9, #0x110]
    mov x0, x20
    movz w1, #0xdc9b
    movk w1, #0x62fe, lsl #16
    call_main 0xbad700
    cbz x0, nd_done
    ldrb w8, [x0, #0x1a6]             // same "open" test as the game (0x33deb10)
    ldrsb w9, [x0, #0x1a5]
    cmp w8, #0
    ccmp w9, #1, #0, eq
    b.lt nd_done
    ldr x0, [x0, #0x28]
    adr x1, nd_small_name
    call_main 0x43e1e0
    cbz x0, nd_done
    mov x21, x0
    adr x22, nd_labels
    mov w1, #44                       // pane record 0x00..0xB0
    mov x2, x22
    bl log_words
    ldr x21, [x21, #8]                // text object (0x43B6B0)
nd_line:
    add x22, x22, #4
    ldrb w8, [x22]
    cbz w8, nd_done
    mov x0, x21
    mov w1, #40
    mov x2, x22
    bl log_words
    add x21, x21, #160
    b nd_line
nd_done:
    ldp x21, x22, [sp, #0x10]
    ldp x29, x30, [sp], #0x20
    ret

nd_small_name: .asciz "T_Small_00"
nd_labels: .ascii "SpaTSo0TSo1TSo2T"
    .byte 0
    .balign 4
 .endif

// Log w1 32-bit words at x0 as hex, after the 4-character label at x2.
log_words:
    sub sp, sp, #LOG_BUFFER
    adr x3, side_prefix
    mov x4, sp
    ldr x5, [x3]
    str x5, [x4], #8
    ldr x5, [x3, #8]
    str x5, [x4], #8
    ldr w5, [x2]
    str w5, [x4], #4
    adr x6, hex_digits
log_word:
    cbz w1, log_flush
    mov w5, #' '
    strb w5, [x4], #1
    ldr w5, [x0], #4
    mov w7, #28
log_nibble:
    lsr w3, w5, w7
    and w3, w3, #15
    ldrb w3, [x6, x3]
    strb w3, [x4], #1
    subs w7, w7, #4
    b.pl log_nibble
    sub w1, w1, #1
    b log_word
log_flush:
    mov w5, #10
    strb w5, [x4], #1
    mov x0, sp
    sub x1, x4, x0
    svc #0x27
    add sp, sp, #LOG_BUFFER
    ret

.balign 8                            // compared with one 16-byte load
player_status_name: .asciz "PlayerStatus_00"
side_prefix: .ascii "[timekeeper] sid"
side_label: .ascii "e TK"
clock_pane_name: .asciz "T_Timekeeper_00"
clock_group_name: .asciz "N_Timekeeper_00"
normal_font: .asciz "Normal"
empty_clock: .byte 0
icon_log_hidden: .ascii "[timekeeper] icon=hide \n"
icon_log_day:    .ascii "[timekeeper] icon=sun  \n"
icon_log_night:  .ascii "[timekeeper] icon=moon \n"
pane_log: .ascii "[timekeeper] PlayerStatus clock and icon panes added\n"
pane_log_end:
