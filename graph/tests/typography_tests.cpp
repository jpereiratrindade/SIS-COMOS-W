// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/typography.hpp"
#include "sis/graph/windows.hpp"
#include <algorithm>
#include <iostream>
#include <sstream>
#include <stdexcept>
using namespace sis::graph;
void check(bool v){if(!v)throw std::runtime_error("graphics assertion failed");}
Color at(const Image& i,int x,int y){return i.pixels.at(static_cast<std::size_t>(y)*static_cast<std::size_t>(i.width)+static_cast<std::size_t>(x));}
int main(int argc,char** argv){try{if(argc!=2)return 2;std::string_view test=argv[1];
 if(test=="coverage"){
  Scene s{16,16,{}};rectangle(s,2.5,2.5,8,8,{0,0,0});const auto i=rasterize(s);check(at(i,2,2)==Color{191,191,191});check(at(i,3,3)==Color{0,0,0});check(at(i,1,2)==Color{255,255,255});check(at(i,2,3)==Color{127,127,127});check(i.pixels==rasterize(s).pixels);check(i.pixels!=rasterize(s,1).pixels);
  Scene t{8,8,{}};rectangle(t,1.5,1.5,4,4,{0,0,0,128});check(at(rasterize(t),1,1)==Color{223,223,223});
  try{(void)rasterize(t,2);}catch(const std::invalid_argument&){return 0;}throw std::runtime_error("invalid sampling accepted");
 }
 if(!outline_typography_enabled())throw std::runtime_error("outline engine unavailable");
 Scene s{400,100,{}};
 if(test=="unicode"){
  check(outline_label(s,10,10,24,"Informação — Ciência",{0,0,0},380)>100);validate(s);check(!s.paths.empty());check(std::any_of(s.paths.begin(),s.paths.end(),[](const Path& p){return std::any_of(p.segments.begin(),p.segments.end(),[](const Segment& seg){return seg.verb==Verb::cubic;});}));
  Scene a{400,100,{}},b=a;check(outline_label(a,10,10,24,"a",{0,0,0},300)>0);check(outline_label(b,10,10,24,"A",{0,0,0},300)>0);check(rasterize(a).pixels!=rasterize(b).pixels);
 }else if(test=="limits"){
  check(outline_label(s,10,10,24,"Informação",{0,0,0},1)==0);check(s.paths.empty());check(outline_label(s,10,10,24,"Informação",{0,0,0},60)<=60);validate(s);for(const auto& p:s.paths)for(const auto& q:p.segments){if(q.verb!=Verb::close)check(q.a.x>=10&&q.a.x<=70);if(q.verb==Verb::cubic)check(q.b.x>=10&&q.b.x<=70&&q.c.x>=10&&q.c.x<=70);}
  for(auto invalid:{std::string_view("\xc3"),std::string_view("\xed\xa0\x80"),std::string_view("a\nb")}){bool rejected=false;try{(void)outline_label(s,0,0,10,invalid,{0,0,0},100);}catch(const std::invalid_argument&){rejected=true;}check(rejected);}
 }else if(test=="replay"){
  auto state=initial(cells(960,528));auto d=desktop_initial({960,528});auto a=desktop_scene(d,state),b=desktop_scene(d,state);std::ostringstream x,y;write_json(x,a);write_json(y,b);check(x.str()==y.str());check(rasterize(a).pixels==rasterize(b).pixels);
 }else return 2;
 return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
