// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/vector.hpp"
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string_view>
using namespace sis::graph;
void check(bool ok){if(!ok)throw std::runtime_error("check failed");}
Color pixel(const Image& i,int x,int y){return i.pixels.at(static_cast<std::size_t>(y)*static_cast<std::size_t>(i.width)+static_cast<std::size_t>(x));}
void rejected(const Scene& s){try{validate(s);}catch(const std::invalid_argument&){return;}throw std::runtime_error("invalid scene accepted");}
int main(int argc,char** argv){try{if(argc!=2)return 2;const std::string_view test=argv[1];
 if(test=="raster"){Scene s{12,12,{}};rectangle(s,-2,-2,7,7,{255,0,0});rectangle(s,2,2,5,5,{0,0,255,128});const auto i=rasterize(s);check(pixel(i,0,0)==Color{255,0,0,255});check(pixel(i,3,3)==Color{127,0,128,255});check(pixel(i,6,6)==Color{127,127,255,255});check(pixel(i,11,11)==Color{255,255,255,255});check(i.pixels==rasterize(s).pixels);}
 else if(test=="curves"){Scene s{50,50,{}};circle(s,25,25,10,{0,0,0});auto i=rasterize(s);check(pixel(i,25,25)==Color{0,0,0});check(pixel(i,15,15)==Color{255,255,255});check(pixel(i,25,14)==Color{255,255,255});check(pixel(i,25,15)==Color{0,0,0});}
 else if(test=="limits"){rejected({0,1,{}});rejected({4097,1,{}});Scene s{4,4,{}};s.paths.push_back({{0,0,0},{{Verb::line,{1,1}}}});rejected(s);s.paths[0].segments[0]={Verb::move,{std::numeric_limits<double>::quiet_NaN(),0}};rejected(s);}
 else if(test=="workspace"){auto s=initial(cells(960,528));auto a=rasterize(workspace(s,960,528));for(int i=0;i<100;++i){s=reduce(s,KeyEvent{Key::menu}).state;check(s.overlay==Overlay::menu);check(hit(s,pointer_cell(10,30))==Target::menu_0);if(i==0)check(rasterize(workspace(s,960,528)).pixels!=a.pixels);s=reduce(s,KeyEvent{Key::menu}).state;check(s.overlay==Overlay::none);}check(rasterize(workspace(s,960,528)).pixels==a.pixels);check(pointer_cell(-1,0)==Point{-1,0});auto tiny=initial(cells(10,10));check(rasterize(workspace(tiny,10,10)).pixels.size()==100);}
 else if(test=="formats"){Scene s{4,4,{}};circle(s,2,2,1,{0,0,0});std::ostringstream j,svg,ppm;write_json(j,s);write_svg(svg,s);write_ppm(ppm,rasterize(s));check(j.str().find("sis-graph.display-list.v1")!=std::string::npos);check(j.str().find("[\"C\"")!=std::string::npos);check(svg.str().find("fill-rule=\"evenodd\"")!=std::string::npos);check(ppm.str().starts_with("P6\n4 4\n255\n"));check(ppm.str().size()==11+48);}
 else return 2;
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
