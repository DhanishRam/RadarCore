cmake_minimum_required(VERSION 3.20)
project(RadarCore C)
set(CMAKE_C_STANDARD 11)
set(K "$ENV{RC_KERNEL}")
set(D "$ENV{RC_DSP}")
set(C "$ENV{RC_CORE}")
set(T ${D}/Source/TransformFunctions)
set(B firmware/board)
add_executable(radarcore.elf
  ${B}/startup.c ${B}/uart.c firmware/main.c
  firmware/rt/acquisition.c firmware/rt/telemetry.c firmware/rt/supervisor.c
  firmware/dsp/range_doppler.c firmware/dsp/cfar.c firmware/tracking/kalman.c
  ${K}/tasks.c ${K}/list.c ${K}/queue.c ${K}/portable/GCC/ARM_CM3/port.c
  ${T}/arm_cfft_q15.c ${T}/arm_cfft_radix4_q15.c ${T}/arm_cfft_init_q15.c
  ${T}/arm_bitreversal2.c ${D}/Source/CommonTables/arm_common_tables.c
  ${D}/Source/CommonTables/arm_const_structs.c)
target_include_directories(radarcore.elf PRIVATE firmware ${K}/include ${K}/portable/GCC/ARM_CM3
  ${D}/Include ${D}/PrivateInclude ${C}/CMSIS/Core/Include)
target_compile_options(radarcore.elf PRIVATE -O2 -g -ffreestanding -fdata-sections -ffunction-sections
  -Wall -Wextra "-ffile-prefix-map=$ENV{HOME}=home" "-ffile-prefix-map=${CMAKE_SOURCE_DIR}=." "-ffile-prefix-map=${K}=kernel"
  "-ffile-prefix-map=${D}=dsp" "-ffile-prefix-map=${C}=core" )
target_compile_definitions(radarcore.elf PRIVATE ARM_MATH_DSP DISABLEFLOAT16 RC_NO_ASSERT=${NO_ASSERT} RC_WRAP_TICK=${WRAP_TICK} RC_TRACE=${TRACE} RC_BROKEN=${BROKEN} RC_FLIP_DOPPLER=${FLIP})
target_link_options(radarcore.elf PRIVATE -nostdlib "-T${CMAKE_SOURCE_DIR}/${B}/board.ld" -Wl,--gc-sections,-Map=radarcore.map)
set_target_properties(radarcore.elf PROPERTIES LINK_DEPENDS "${CMAKE_SOURCE_DIR}/${B}/board.ld")
target_link_libraries(radarcore.elf PRIVATE c gcc)
