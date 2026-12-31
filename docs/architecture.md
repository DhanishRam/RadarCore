# Execution and memory

## One producer, one consumer

The board vector table starts at 0. Reset copies initialized data, clears BSS and hands execution to C. The GNU ARM_CM3 FreeRTOS port switches integer contexts on this soft-float Cortex-M4. SVC, PendSV and SysTick go directly to the port. A 25 MHz core clock and reload 24,999 give a 1 kHz tick. The smoke log and debugger record the effective IRQ priority 0xA0, below the urgency of the 0x80 system-call ceiling. Port assertions check interrupt priority compatibility. Stacks are static and overflow checking is enabled.

| Context | Priority | Responsibility |
| --- | ---: | --- |
| Supervisor | 5 | Every 5 ticks check age since first pending work or the most recent completion |
| Acquisition | 4 | Validate metadata, reserve a free slot, copy and checksum bytes, queue index, pend IRQ0 |
| DSP | 3 | Wait on a notification, drain the ring, compute a private tracker update, commit under lock |
| Logger | 2 | Serialize bounded record snapshots and emit final counters |
| Idle | 0 | Wait for interrupt |

The copy models acquisition. IRQ0 is raised in software through NVIC ISPR. Its handler acknowledges the slot and notifies the DSP task with the ISR-safe API and requests a switch. A notification is a wakeup. The two-entry ring preserves every queued descriptor even if wakeups combine.

The owner progresses from FREE to FILLING, READY, PROCESSING and FREE. A full pipeline drops the newest release. Bounds and length checks precede access. Firmware reads samples and transport metadata from a logically read-only 2 MiB window beginning at 0x00200000. The linker confines code and initializers below it. The host retains all truth and signal parameters. For exact input sizes see each run's inputs.json.

## Stalls and publication

When busy changes from zero to one the acquisition task arms the watchdog. Only completion refreshes the timer while more work remains. An empty pipeline disarms it. A trip increments the generation and invalidates all tracks. Two outstanding slots count as cancelled immediately. Slots remain occupied until the worker reaches its commit point. It compares generations under the same task lock, discards the stale candidate and drains the cancelled queue before allowing reuse. Results carry a generation. The first fresh completion holds publication and the second can confirm tracks.

The delay hook blocks after calculation and before publication. This makes the negative control exercise a plausible stale write. A second test delays frame 4 after confirmation. A permanently frozen worker would never acknowledge cancellation. A stopped CPU cannot run this software supervisor. Production recovery would require an independent watchdog and an explicit peripheral reset sequence.

## Backpressure and omitted interrupts

The logger owns four immutable snapshots. Full telemetry loses the newest observation and increments a counter independently of acquisition drops. A TX readiness check has a finite read budget. The software supervisor can wake the worker when a pending interrupt never acknowledges the last READY slot. Only successful processing can refresh the progress watchdog. The [fault matrix](fmea.md) lists the exact checks and the boundary of recovery.

The board API owns MMIO, the virtual timebase, wakeup and IRQ operations, and semihosted exit. The acquisition API owns the sample bank and typed descriptors. Neither CFAR nor tracking links to the scheduler. These boundaries allow host sanitizers and alternate compiler tests. The startup and interrupt port still target MPS2-AN386.

## RAM from the release map

| Region | Bytes |
| --- | ---: |
| Two raw I/Q slots | 32,768 |
| Complex range workspace and power map | 16,384 |
| Static task stacks, including idle | 7,936 |
| Four UART snapshots | 1,168 |
| Other BSS, task controls, tracker, ownership and alignment | 1,216 |
| Initialized data | 8 |
| Reserved main and exception stack | 4,096 |
| **Total** | **63,576** |

BSS is 59,472 bytes. The five statically allocated task stacks are already included. Automatic variables such as the 512-byte FFT scratch and 520-byte corruption mask live on the worker stack. The main stack high address leaves 67,496 bytes in the 128 KiB region. The release ELF has 68 vector bytes, 25,848 bytes of text and constants, eight bytes of exception index and eight initialized data bytes. Symbols stay on the host.

The separate trace ELF reserves an additional 8,192 bytes for centred complex Doppler values, lifting total RAM to 71,768 bytes. Release firmware rejects requests for this diagnostic. The earlier reference image used 84,272 bytes. The 20,696-byte reduction also includes stack and FIFO sizing changes. Look at the linker map and measured stack margins together.

A 40-frame bank occupies 656,192 bytes including descriptors. A 100-frame noise bank uses 1,640,432 bytes. Each timing run stores ten raw frames and 10,000 distinct descriptors, 363,872 bytes total. Banks and host UART logs sit outside mutable firmware RAM. A board port would replace this arrangement with a live acquisition driver.
