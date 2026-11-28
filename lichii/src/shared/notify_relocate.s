// Shared HUD notification relocation for Always-On Rupee Counter and HUD of Time.
// Target: OoT (Switch 2) update v131072, main Build ID E0F3CCFAF50065AE...3348.
//
// One source, assembled into both modules:
//   NOTIFY_MODULE = 1  HUD of Time: x19 = main base (preserved here).
//   NOTIFY_MODULE = 2  Always-On Rupee Counter: main reached through mcall/mload32
//                      (src/common/module.s); x19 is not used.
// Constants (NR_*) come from src/shared/notify_geometry.py; SLOT_EDGE_SHIFT from the
// memory registry.
//
// notify_relocate(x0 = UI screen manager, non-NULL)
//
// Auto-Save, SaveLoadIcon_00 (typed lookup 0xBAE240, hash 0x8BF6272F):
//   The native "EnableText" state animation writes N_InOut_00.x every time it is
//   applied: -1720 = icon + "Saving" text (bottom left), +1740 = icon only (bottom
//   right). N_InOut_00 is therefore never written here. Its parent RootPane has no
//   animation tracks, so while the text variant is active RootPane gets an absolute
//   scale + translate that lands the group under the HUD stack; otherwise RootPane
//   is put back only if it holds our values. In/Out fades (N_InOut_00 alpha) and
//   all timing stay native.
// Current Location, Location_00 (typed lookup 0xBAD700, hash 0x62FEDC9B):
//   N_SmallDisplay_00 is the small location name. LocationIn animates only its
//   alpha (and material colours); nothing animates its translate, so it is set to
//   an absolute top-centre target. The large title card (N_LargeDisplay_00) is left
//   native; the game hides the gameplay HUD while it is shown.
//
// Every write is an absolute value computed from constants and the Edge-to-Edge
// shift (registered slot, f32, constant after module initialisation), so running
// two copies per frame cannot drift and gives the same result in either order.
// Pane translate goes through the native SetTranslate (0x20A3E0), which returns
// early when the value is unchanged and marks the pane dirty otherwise.

.macro ncall address
.if NOTIFY_MODULE == 1
    movz w16, #(\address & 0xffff)
    movk w16, #(\address >> 16), lsl #16
    add x16, x19, x16
    blr x16
.else
    mcall \address
.endif
.endm

.macro nfloat sreg, wreg, name
    movz \wreg, #\name\()_HI, lsl #16
.if \name\()_LO
    movk \wreg, #\name\()_LO
.endif
    fmov \sreg, \wreg
.endm

    .balign 4
notify_relocate:
    stp x29, x30, [sp, #-0x30]!
    stp x20, x21, [sp, #0x10]
    stp x22, x23, [sp, #0x20]
    mov x20, x0
.if NOTIFY_MODULE == 1
    movz w8, #SLOT_EDGE_SHIFT_LO
    movk w8, #SLOT_EDGE_SHIFT_HI, lsl #16
    ldr w21, [x19, x8]                // Edge-to-Edge shift, f32 bits (0 = inactive)
.else
    mload32 w21, x21, SLOT_EDGE_SHIFT
.endif

// ---- Auto-Save -------------------------------------------------------------
    mov x0, x20
    movz w1, #0x272f
    movk w1, #0x8bf6, lsl #16         // Murmur3("SaveLoadIcon_00")
    ncall 0xbae240                    // typed FindScreen<SaveLoadIcon>
    cbz x0, nr_location
    ldr x22, [x0, #0x28]              // screen layout (always set; the game does not check)
    mov x0, x22
    adr x1, nr_inout_name
    ncall 0x43e1e0                    // FindPane
    cbz x0, nr_location
    ldr w23, [x0, #0x6c]              // N_InOut_00 translate X (float bits)
    mov x0, x22
    adr x1, nr_root_name
    ncall 0x43e1e0                    // "RootPane" is special-cased; never NULL
    mov x22, x0                       // RootPane
    ldr w9, [x22, #0x6c]              // current RootPane X
    movz w10, #NR_SAVE_ROOT_X_HI, lsl #16
    movk w10, #NR_SAVE_ROOT_X_LO
    fmov s2, w10
    fmov s3, w21
    fsub s2, s2, s3                   // the left HUD edge moved out by the shift
    fmov w10, s2                      // our RootPane X for this session
    movz w8, #NR_SAVE_NATIVE_X_HI, lsl #16
    cmp w23, w8
    b.ne nr_save_restore
    movz w8, #NR_SAVE_SCALE_HI, lsl #16
    movk w8, #NR_SAVE_SCALE_LO
    stp w8, w8, [x22, #0x60]          // RootPane scale X/Y (as the Rupee counter does)
    fmov s0, w10
    nfloat s1, w8, NR_SAVE_ROOT_Y
    b nr_save_set
nr_save_restore:                      // icon-only or animated: native unless ours
    cmp w9, w10
    b.ne nr_location
    mov w8, #0x3f800000
    stp w8, w8, [x22, #0x60]
    fmov s0, wzr
    fmov s1, wzr
nr_save_set:
    mov x0, x22
    ncall 0x20a3e0                    // SetTranslate (dirty only when changed)

// ---- Current Location --------------------------------------------------------
nr_location:
    mov x0, x20
    movz w1, #0xdc9b
    movk w1, #0x62fe, lsl #16         // Murmur3("Location_00")
    ncall 0xbad700                    // typed FindScreen<Location>
    cbz x0, nr_done
    ldr x23, [x0, #0x2d8]             // T_Small_00, stored by the screen ctor (0x33DE6F4)
    cbz x23, nr_done
    ldr x0, [x0, #0x28]
    adr x1, nr_small_name
    ncall 0x43e1e0
    cbz x0, nr_done
    // T_Small_00 is left-aligned and starts at N_SmallDisplay_00.x; its measured
    // text width (draw rect, pane +0x8C; capped at the 1300-unit box) is current
    // for the name on screen (0 for empty text). Centre: x = -width / 2.
    ldr s0, [x23, #0x8c]
    fmov s2, #-0.5
    fmul s0, s0, s2
    nfloat s1, w8, NR_LOC_Y
    ncall 0x20a3e0
nr_done:
    ldp x22, x23, [sp, #0x20]
    ldp x20, x21, [sp, #0x10]
    ldp x29, x30, [sp], #0x30
    ret

nr_inout_name: .asciz "N_InOut_00"
nr_root_name: .asciz "RootPane"
nr_small_name: .asciz "N_SmallDisplay_00"
    .balign 4
