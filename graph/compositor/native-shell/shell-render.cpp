// SPDX-License-Identifier: GPL-3.0-only
#include "shell-render.h"
#include "sis/graph/vector.hpp"
#include <string_view>
using namespace sis::graph;
extern "C" int sis_shell_render(uint32_t *pixels, int w, int h, int kind,
        const char *const *rows, int n, const char *status) {
    try {
        if (!pixels || w<1 || h<1 || w>max_dimension || h>max_dimension || n<0 || n>24) return 0;
        const Color dark{29,49,43}, ink{28,49,43}, white{255,255,255}, accent{190,217,199}, pale{232,238,232};
        Scene s{w,h,{}};
        rectangle(s,0,0,w,h,kind?pale:dark);
        if (!kind) {
            rectangle(s,0,0,132,h,accent);
            label_fit(s,8,8,2,"SIS / Apps",ink,124);
            label_fit(s,140,8,2,"Chat",white,64);
            label_fit(s,212,8,2,"Terminal",white,100);
            label_fit(s,320,8,2,"Next",white,64);
            label_fit(s,392,8,2,"Close",white,64);
            label_fit(s,464,8,2,"Exit",white,56);
            if(w>535) label_fit(s,532,8,1,status?status:"",white,w-536);
        } else {
            for(int i=0;i<n;i++) {
                if(i%2==0) rectangle(s,0,i*SIS_ROW_HEIGHT,w,SIS_ROW_HEIGHT,accent);
                label_fit(s,8,i*SIS_ROW_HEIGHT+8,1,rows[i]?rows[i]:"",ink,w-16);
            }
        }
        auto image=rasterize(s,1);
        for(size_t i=0;i<image.pixels.size();++i) {
            const auto p=image.pixels[i];
            pixels[i]=0xff000000u | (uint32_t(p.r)<<16) | (uint32_t(p.g)<<8) | uint32_t(p.b);
        }
        return 1;
    } catch (...) { return 0; }
}
