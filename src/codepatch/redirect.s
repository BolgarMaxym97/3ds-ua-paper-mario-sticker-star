@ Selective RomFS redirection for Paper Mario: Sticker Star, assembled by tools/codepatch.py into
@ code.ips.
@
@ Luma's LayeredFS (romfsredir.s) tries the SD card before *every* RomFS file the game opens, and
@ on Old 3DS each failed SD lookup costs time on every load. This hook goes to the SD card only for
@ the files the patch ships: their paths' hashes are listed after the code, and every other open
@ stays on the game's own path. The patch files live outside .../romfs, so Luma does not install
@ its own hook.
@
@ The words marked "filled in" are written by codepatch.py: the two displaced first
@ instructions of the hooked functions, the branches out of the payload and the hash table.

.arm
.syntax unified
.text

@ The displaced first instruction of each hooked function, then the way back into it.
open_first:
    .word   0                       @ filled in: first instruction of fsOpenFileDirectly
open_back:
    .word   0                       @ filled in: b fsOpenFileDirectly + 4
try_first:
    .word   0                       @ filled in: first instruction of fsTryOpenFile
try_back:
    .word   0                       @ filled in: b fsTryOpenFile + 4

@ fsOpenFileDirectly jumps here. When the game mounts its RomFS (archive 3), also mount
@ the SD card as "ua:".
mount:
    cmp     r3, #3
    bne     open_first
    push    {r0-r4, lr}
    sub     sp, sp, #4
    mov     r1, #9                  @ ARCHIVE_SDMC
    mov     r0, sp
call_mount:
    .word   0                       @ filled in: bl fsMountArchive
    mov     r3, #0
    mov     r2, #0
    ldr     r1, [sp]
    adr     r0, archive_name
call_register:
    .word   0                       @ filled in: bl fsRegisterArchive
    add     sp, sp, #4
    pop     {r0-r4, lr}
    b       open_first

@ fsTryOpenFile jumps here, r1 = UTF-16 path. "rom:/<path>" with <path> in the hash table is
@ tried as "ua:/luma/titles/<TID>/ua/<path>" first, every other path goes straight on.
redirect:
    push    {r0-r12, lr}
    adr     r3, rom_mount
    mov     r4, r1
    mov     r5, #4
1:  ldrb    r6, [r3], #1
    ldrh    r7, [r4], #2
    cmp     r6, r7
    bne     passthrough
    subs    r5, r5, #1
    bne     1b
2:  ldrh    r7, [r4], #2            @ skip the slashes after "rom:"
    cmp     r7, #'/'
    beq     2b
    sub     r4, r4, #2              @ r4 = the path inside the RomFS

    ldr     r0, fnv_basis           @ FNV-1a over the UTF-16 code units of the path
    ldr     r6, fnv_prime
    mov     r8, r4
3:  ldrh    r7, [r8], #2
    cmp     r7, #0
    beq     4f
    eor     r0, r0, r7
    mul     r0, r0, r6
    b       3b
4:  adr     r3, hash_count
    ldr     r5, [r3], #4
5:  subs    r5, r5, #1
    bmi     passthrough
    ldr     r6, [r3], #4
    cmp     r6, r0
    bne     5b

take:
    sub     sp, sp, #0x400
    mov     r5, sp
    adr     r3, sd_path
6:  ldrb    r6, [r3], #1
    cmp     r6, #0
    strhne  r6, [r5], #2
    bne     6b
    mov     r6, #'/'
    strh    r6, [r5], #2
7:  ldrh    r6, [r4], #2
    strh    r6, [r5], #2
    cmp     r6, #0
    bne     7b

    ldr     r0, [sp, #0x400]        @ the caller's r0, r2, r3 as pushed on entry
    ldr     r2, [sp, #0x408]
    ldr     r3, [sp, #0x40c]
    mov     r1, sp
    mov     lr, pc                  @ = the add below
    b       try_first
    add     sp, sp, #0x400
    cmp     r0, #0
    pop     {r0-r12, lr}
    moveq   r0, #0
    bxeq    lr
    b       try_first

passthrough:
    pop     {r0-r12, lr}
    b       try_first

rom_mount:
    .ascii  "rom:"
archive_name:
    .asciz  "ua:"
sd_path:
    .asciz  "ua:/luma/titles/00040000000A5F00/ua"
    .balign 4
fnv_basis:
    .word   0x811C9DC5
fnv_prime:
    .word   0x01000193
@ filled in: the number of files, then the FNV-1a hash of each one's RomFS path ("messages/...").
hash_count:
    .word   0
