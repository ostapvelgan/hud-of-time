// Standalone Horizon NSO, with no imports or runtime patcher.
// build_probe.py writes the MOD0 pointer at byte 4 and supplies DT_INIT.
ret
.word 0x1000
.space 24

initialize:
    stp x29, x30, [sp, #-0x50]!
    mov x29, sp
    adr x2, initialize
    mov w9, #96                       // suite: more modules may sit between us and main
find_main:
    add x0, sp, #0x10                // MemoryInfo, 0x28 bytes
    mov x1, xzr
    svc #6                           // QueryMemory(x0 = info, x2 = address)
    cbnz w0, init_failed
    ldp x8, x10, [sp, #0x10]          // mapping start and length
    ldr w11, [sp, #0x28]              // permission
    cmp w11, #5                      // readable and executable
    b.ne previous_mapping
    movz w11, #MAIN_TEXT_SPAN_LO
    movk w11, #MAIN_TEXT_SPAN_HI, lsl #16
    cmp x10, x11
    b.lo previous_mapping
    ldr w10, [x8, #4]
    movz w11, #MAIN_MOD0_LO
    movk w11, #MAIN_MOD0_HI, lsl #16  // exact target MOD0 offset
    cmp w10, w11
    b.eq check_bridge
previous_mapping:
    cbz x8, init_failed
    sub x2, x8, #1
    subs w9, w9, #1
    b.ne find_main
    b init_failed
check_bridge:
    movz w10, #HOOK_TIME_UI_UPDATE_LO
    movk w10, #HOOK_TIME_UI_UPDATE_HI, lsl #16
    ldr w10, [x8, x10]
    movz w11, #SIG_TIME_UI_UPDATE_LO
    movk w11, #SIG_TIME_UI_UPDATE_HI, lsl #16   // BL to the registered UI bridge
    cmp w10, w11
    b.ne init_failed
    adrp x10, DATA_PAGE
    str x8, [x10, #0x100]             // module-owned base pointer
    movz w10, #SLOT_TIME_UI_LO
    movk w10, #SLOT_TIME_UI_HI, lsl #16         // registered slots: time_ui, time_layout = +8
    add x10, x8, x10
    ldr x11, [x10]
    cbnz x11, init_failed
.if HUD
    movz w11, #HOOK_TIME_LAYOUT_LO
    movk w11, #HOOK_TIME_LAYOUT_HI, lsl #16
    ldr w11, [x8, x11]
    movz w12, #SIG_TIME_LAYOUT_LO
    movk w12, #SIG_TIME_LAYOUT_HI, lsl #16
    cmp w11, w12
    b.ne init_failed
    add x12, x10, #8
    ldr x11, [x12]
    cbnz x11, init_failed
    adr x11, construct_layout
    stlr x11, [x12]
    adr x11, update_clock
.else
    adr x11, update
.endif
    stlr x11, [x10]                  // publish after base is available
    adr x0, init_ok
    adr x1, init_failed_text
    b init_log
init_failed:
    adr x0, init_failed_text
    adr x1, init_end
init_log:
    sub x1, x1, x0
    svc #0x27
    ldp x29, x30, [sp], #0x50
    ret

// Use the monotonic guest counter only to throttle trace lines. Displayed
// hours and minutes are derived exclusively from the game's world clock.
.if NOTIFY_DIAG
// Notification test round only: the 1 Hz trace sample is compiled out to make
// room for notify_diag in the one-page module. Release builds keep it.
update:
    ret
.else
update:
    adrp x9, DATA_PAGE
    mrs x10, cntpct_el0
    ldr x11, [x9, #0x108]
    cmp x10, x11
    b.lo update_return
    mrs x11, cntfrq_el0
    add x10, x10, x11
    str x10, [x9, #0x108]
    stp x29, x30, [sp, #-0x60]!
    mov x29, sp
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    ldr x19, [x9, #0x100]
    bl hud_gate
    mov w20, w0
    movz w8, #0xeab0
    movk w8, #0x4e7, lsl #16
    ldr x8, [x19, x8]
    cbz x8, world_missing
    ldr x0, [x8, #0x578]
    cbz x0, world_missing
    ldr x8, [x0]
    ldr x8, [x8, #0x30]
    blr x8
    mov w21, w0
    mov w22, #1
    b log_sample
world_missing:
    mov w21, wzr
    mov w22, wzr
log_sample:
    add x2, sp, #0x30
    adr x0, sample_text
    adr x1, init_ok
copy_sample:
    ldrb w8, [x0], #1
    strb w8, [x2], #1
    cmp x0, x1
    b.lo copy_sample
    add x2, sp, #0x49                // world bit
    add w8, w22, #'0'
    strb w8, [x2]
    add w8, w20, #'0'
    strb w8, [x2, #-8]              // HUD bit
    add x2, sp, #0x4f                // raw seconds, eight hex digits
    mov w0, w21
    mov w1, #28
    adr x4, hex_digits
write_hex:
    lsr w8, w0, w1
    and w8, w8, #15
    ldrb w8, [x4, x8]
    strb w8, [x2], #1
    subs w1, w1, #4
    b.pl write_hex
    // Positive modulo is also the game's convention for negative values.
    movz w8, #0x5180
    movk w8, #1, lsl #16
    sdiv w9, w21, w8
    msub w9, w9, w8, w21
    add w10, w9, w8
    cmp w9, #0
    csel w9, w10, w9, lt
    mov w8, #60
    udiv w9, w9, w8
    udiv w0, w9, w8
    msub w21, w0, w8, w9
    add x2, sp, #0x58
    bl write_two
    add x2, sp, #0x5b
    mov w0, w21
    bl write_two
    add x0, sp, #0x30
    mov x1, #46
    svc #0x27
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp], #0x60
update_return:
    ret

write_two:
    mov w8, #10
    udiv w9, w0, w8
    msub w10, w9, w8, w0
    add w9, w9, #'0'
    add w10, w10, #'0'
    strb w9, [x2]
    strb w10, [x2, #1]
    ret
.endif

// Same native PlayerStatus checks used by Always-On Rupee Counter v0.5.
hud_gate:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    movz w10, #0xe090
    movk w10, #0x4c7, lsl #16
    ldr x8, [x19, x10]
    ldr x0, [x8]
    cbz x0, hidden
    ldr w8, [x0, #0xb8]
    tbnz w8, #14, hidden
    mov w1, wzr
    movz w8, #0xc100
    movk w8, #0xbc, lsl #16
    add x8, x19, x8
    blr x8
    tbnz w0, #0, hidden
    movz w8, #0xe098
    movk w8, #0x4c7, lsl #16
    ldr x8, [x19, x8]
    ldr x0, [x8]
    cbz x0, hidden
    movz w1, #0x1c3c
    movk w1, #0x5c7f, lsl #16
    movz w8, #0x7240
    movk w8, #0x83, lsl #16
    add x8, x19, x8
    blr x8
    cbz x0, hidden
    ldrb w8, [x0, #0x1a8]
    tbz w8, #0, hidden
    movz w8, #0x87f0
    movk w8, #0xa6, lsl #16
    add x8, x19, x8
    blr x8
    and w0, w0, #1
    b gate_done
hidden:
    mov w0, wzr
gate_done:
    ldp x29, x30, [sp], #16
    ret

hex_digits: .ascii "0123456789abcdef"
sample_text: .ascii "[timekeeper] hud=0 world=0 raw=00000000 00:00\n"
init_ok: .ascii "[timekeeper] probe ready\n"
init_failed_text: .ascii "[timekeeper] bridge unavailable\n"
init_end:
