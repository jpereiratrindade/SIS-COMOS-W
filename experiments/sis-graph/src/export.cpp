// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/windows.hpp"
#include "sis/graph/typography.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

int main(int argc,char** argv){
 using namespace sis::graph;
 try{
  if(argc<2||argc>3){std::cerr<<"usage: sis-graph-export OUTPUT_DIR [normal|menu|confirm|desktop|desktop-menu|typography]\n";return 2;}
  const std::string mode=argc==3?argv[2]:"normal";
  auto state=initial(cells(960,528));
  if(mode=="menu"||mode=="confirm"||mode=="desktop-menu")state=reduce(state,KeyEvent{Key::menu}).state;
  if(mode=="confirm"){state=reduce(state,KeyEvent{Key::next}).state;state=reduce(state,KeyEvent{Key::next}).state;state=reduce(state,KeyEvent{Key::activate}).state;}
  else if(mode!="normal"&&mode!="menu"&&mode!="desktop"&&mode!="desktop-menu"&&mode!="typography")throw std::invalid_argument("unknown mode");
  auto scene=(mode=="desktop"||mode=="desktop-menu")?desktop_scene(desktop_initial({960,528}),state):workspace(state,960,528);
  if(mode=="typography"){
   if(!outline_typography_enabled())throw std::runtime_error("typography disabled");
   scene={960,528,{}};rectangle(scene,0,0,960,528,{248,249,242});rectangle(scene,0,0,960,68,{29,49,43});
   (void)outline_label(scene,24,12,36,"SIS-GRAPH / Tipografia vetorial",{255,255,255},910);
   (void)outline_label(scene,24,100,32,"Informação, ciência e ação",{28,49,43},910);
   (void)outline_label(scene,24,160,22,"ÁÉÍÓÚ ã õ ç ê — Árvore de recursos",{28,49,43},910);
   (void)outline_label(scene,24,215,18,"0123456789 /local/display / Pesquisa",{28,49,43},910);
   (void)outline_label(scene,24,265,14,"AVATAR office — ffi / composição OpenType",{28,49,43},910);
   (void)outline_label(scene,24,310,11,"Mesma geometria: monitor, PPM, PNG, SVG e PDF",{28,49,43},910);
   circle(scene,780,420,54,{31,108,92,180});rectangle(scene,752.5,397.5,100.5,60.5,{107,142,126,150});
  }
  const std::filesystem::path dir=argv[1];std::filesystem::create_directories(dir);
  {std::ofstream f(dir/"workspace.json");write_json(f,scene);f.close();if(!f)throw std::runtime_error("JSON close failed");}
  {std::ofstream f(dir/"workspace.svg");write_svg(f,scene);f.close();if(!f)throw std::runtime_error("SVG close failed");}
  {std::ofstream f(dir/"workspace.ppm",std::ios::binary);write_ppm(f,rasterize(scene));f.close();if(!f)throw std::runtime_error("PPM close failed");}
  std::cout<<"SIS Display List + SVG + PPM: "<<dir<<'\n';
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
