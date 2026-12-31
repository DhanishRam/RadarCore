ENTRY(Reset_Handler)
MEMORY {
 CODE (rx) : ORIGIN = 0, LENGTH = 2M
 RAM (rwx) : ORIGIN = 0x20000000, LENGTH = 128K
}
SECTIONS {
 .vectors : { KEEP(*(.vectors)) } > CODE
 .text : { *(.text*) *(.rodata*) . = ALIGN(4); } > CODE
 .ARM.exidx : { *(.ARM.exidx*) } > CODE
 .data : { _data = .; *(.data*) . = ALIGN(4); _edata = .; } > RAM AT> CODE
 _load = LOADADDR(.data);
 .bss (NOLOAD) : { _bss = .; *(.bss*) *(COMMON) . = ALIGN(8); _ebss = .; } > RAM
 .msp (NOLOAD) : { . += 4096; _stack = .; } > RAM
 ASSERT(_load + SIZEOF(.data) <= 0x00200000, "image overlaps sample bank")
 ASSERT(_stack <= 0x20020000, "working memory overflow")
}
