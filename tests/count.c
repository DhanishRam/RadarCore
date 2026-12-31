/* SPDX-License-Identifier: GPL-2.0-or-later
 * QEMU system-mode test plugin. One CPU, one TCG thread, no shared counters.
 * Count instruction dispatches, including boot, RTOS, IRQs and UART.
 */
#include <stdio.h>
#include <qemu-plugin.h>
QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
static uint64_t n;
static void step(unsigned cpu, void *data) { (void)cpu; (void)data; n++; }
static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
    (void)id;
    for (size_t i=0;i<qemu_plugin_tb_n_insns(tb);i++)
        qemu_plugin_register_vcpu_insn_exec_cb(qemu_plugin_tb_get_insn(tb,i),step,QEMU_PLUGIN_CB_NO_REGS,NULL);
}
static void done(qemu_plugin_id_t id,void *opaque) {
    (void)id; (void)opaque;
    fprintf(stderr,"DISPATCHES %" PRIu64 "\n",n);
}
QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id,const qemu_info_t *info,int argc,char **argv) {
    (void)info; (void)argc; (void)argv;
    qemu_plugin_register_vcpu_tb_trans_cb(id,translate);
    qemu_plugin_register_atexit_cb(id,done,NULL);
    return 0;
}
