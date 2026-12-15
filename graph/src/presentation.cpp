// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/presentation.hpp"
#include <algorithm>
#include <stdexcept>
#include <utility>
namespace sis::graph {
namespace {
void check(const Image& i){
    if(i.width<1||i.height<1||i.width>max_dimension||i.height>max_dimension||
       i.pixels.size()!=static_cast<std::size_t>(i.width)*static_cast<std::size_t>(i.height))
        throw std::invalid_argument("invalid presentation image");
}
}
Damage frame_damage(const Image* previous,const Image& next){
    check(next);
    if(previous)check(*previous);
    if(!previous||previous->width!=next.width||previous->height!=next.height)
        return {{0,0,next.width,next.height},static_cast<std::uint64_t>(next.pixels.size()),true};
    int left=next.width,top=next.height,right=-1,bottom=-1;
    std::uint64_t count=0;
    std::size_t index=0;
    for(int y=0;y<next.height;++y)for(int x=0;x<next.width;++x,++index){
        if(previous->pixels[index]==next.pixels[index])continue;
        ++count;left=std::min(left,x);top=std::min(top,y);right=std::max(right,x);bottom=std::max(bottom,y);
    }
    if(!count)return {};
    return {{left,top,right-left+1,bottom-top+1},count,false};
}
Damage FrameHistory::submit(Image next){
    const auto damage=frame_damage(latest(),next);
    latest_=std::move(next);
    return damage;
}
}
