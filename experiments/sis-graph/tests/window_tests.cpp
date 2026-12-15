// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/windows.hpp"
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string_view>
using namespace sis::graph;
void check(bool b){if(!b)throw std::runtime_error("window assertion failed");}
void click(Desktop& d,Point p){desktop_down(d,p);desktop_up(d,p);}
int main(int argc,char** argv){try{if(argc!=2)return 2;const std::string_view c=argv[1];auto d=desktop_initial({960,528});check(desktop_invariant(d));
 if(c=="stacking"){auto first=d.stack.front().id;click(d,{18,65});check(d.stack.back().id==first);window_cycle(d);check(d.stack.back().id!=first);}
 else if(c=="drag"){auto r=d.stack.back().frame;Point p{r.x+10,r.y+8};desktop_down(d,p);desktop_motion(d,{p.x-25,p.y-20});desktop_up(d,{p.x-25,p.y-20});check(d.stack.back().frame.x==r.x-25&&d.stack.back().frame.y==r.y-20);check(!d.grab);desktop_down(d,{d.stack.back().frame.x+10,d.stack.back().frame.y+8});desktop_cancel(d);check(!d.grab);}
 else if(c=="resize"){auto r=d.stack.back().frame;Point p{r.x+r.w-2,r.y+r.h-2};desktop_down(d,p);desktop_up(d,{p.x-50,p.y-30});check(d.stack.back().frame.w==r.w-50&&d.stack.back().frame.h==r.h-30);}
 else if(c=="lifecycle"){auto r=d.stack.back().frame;auto id=d.stack.back().id;click(d,{r.x+r.w-36,r.y+8});check(d.stack.back().restore==r);auto m=d.stack.back().frame;click(d,{m.x+m.w-36,m.y+8});check(d.stack.back().frame==r&&!d.stack.back().restore);desktop_down(d,{r.x+r.w-10,r.y+8});desktop_up(d,{0,0});check(d.stack.back().id==id);click(d,{r.x+r.w-10,r.y+8});check(d.stack.size()==2);check(window_open(d,WindowKind::console).has_value());}
 else if(c=="composition"){auto s=initial(cells(960,528));auto a=rasterize(desktop_scene(d,s));window_cycle(d);check(a.pixels!=rasterize(desktop_scene(d,s)).pixels);s=reduce(s,KeyEvent{Key::menu}).state;check(a.pixels!=rasterize(desktop_scene(d,s)).pixels);}
 else if(c=="bounds"){for(int i=0;i<30;++i)(void)window_open(d,WindowKind::research);check(d.stack.size()==max_windows);check(!window_open(d,WindowKind::console));auto r=d.stack.back().frame;desktop_down(d,{r.x+10,r.y+8});desktop_up(d,{std::numeric_limits<int>::min(),std::numeric_limits<int>::max()});check(desktop_invariant(d));for(auto sz:{Size{1,1},Size{288,198},Size{4096,4096}}){desktop_resize(d,sz);check(desktop_invariant(d));}while(!d.stack.empty())window_close(d,d.stack.back().id);check(desktop_invariant(d));}
 else return 2;check(desktop_invariant(d));return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
