// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/presentation.hpp"
#include <iostream>
#include <stdexcept>
#include <string_view>
using namespace sis::graph;
void check(bool ok){if(!ok)throw std::runtime_error("presentation check failed");}
Image image(int w,int h){return {w,h,std::vector<Color>(static_cast<std::size_t>(w*h),{255,255,255})};}
int main(int argc,char** argv){try{
    if(argc!=2)return 2;std::string_view test=argv[1];
    if(test=="damage"){
        auto a=image(8,6),b=a;check(frame_damage(nullptr,a)==Damage{{0,0,8,6},48,true});
        check(frame_damage(&a,b)==Damage{});b.pixels[9]={0,0,0};b.pixels[46]={0,0,0};
        check(frame_damage(&a,b)==Damage{{1,1,6,5},2,false});
        check(frame_damage(&b,a)==frame_damage(&a,b));
    }else if(test=="resize"){
        FrameHistory h;check(!h.latest());check(h.submit(image(4,5)).full);
        check(h.submit(image(5,4))==Damage{{0,0,5,4},20,true});
        check(h.latest()->width==5&&h.latest()->height==4);check(h.submit(image(5,4))==Damage{});
    }else if(test=="limits"){
        FrameHistory h;(void)h.submit(image(4,4));
        for(auto bad:{Image{0,1,{}},Image{4097,1,{}},Image{3,3,{}}}){
            bool refused=false;try{(void)h.submit(bad);}catch(const std::invalid_argument&){refused=true;}check(refused);
        }check(h.latest()->width==4&&h.latest()->pixels.size()==16);
    }else if(test=="replay"){
        FrameHistory h;auto s=initial(cells(480,264));auto original=rasterize(workspace(s,480,264));
        (void)h.submit(original);
        for(int n=0;n<3;++n){s=reduce(s,KeyEvent{Key::menu}).state;auto d=h.submit(rasterize(workspace(s,480,264)));check(d.changed>0&&!d.full&&d.bounds.w<480);s=reduce(s,KeyEvent{Key::menu}).state;check(h.submit(rasterize(workspace(s,480,264)))==d);check(h.latest()->pixels==original.pixels);}
    }else return 2;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
