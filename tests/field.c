/* Read only power maps. Labels and coordinate matching stay in Python. */
#include "dsp/cfar.h"
#include <stdio.h>
int main(int argc,char **argv) {
    if(argc!=2 || (argv[1][0]!='0' && argv[1][0]!='1'))return 1;
    rc_configure((unsigned)(argv[1][0]-'0'));
    static uint32_t map[64][32];
    size_t n;
    while((n=fread(map,1,sizeof map,stdin))!=0) {
        rc_detections_t d;
        if(n!=sizeof map || !rc_cfar(map,&d))return 2;
        printf("%u",d.count);
        for(unsigned j=0;j<d.count;j++)
            printf(" %u %u %u",d.peaks[j].cell,d.peaks[j].power,d.confidence[j]);
        puts("");
    }
    return ferror(stdin)?3:0;
}
