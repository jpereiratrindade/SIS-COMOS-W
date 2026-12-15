// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/vector.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

int main(int argc,char** argv){
 using namespace sis::graph;
 try{
  if(argc<2||argc>3){std::cerr<<"usage: sis-graph-export OUTPUT_DIR [normal|menu|confirm]\n";return 2;}
  const std::string mode=argc==3?argv[2]:"normal";
  auto state=initial(cells(960,528));
  if(mode=="menu"||mode=="confirm")state=reduce(state,KeyEvent{Key::menu}).state;
  if(mode=="confirm"){state=reduce(state,KeyEvent{Key::next}).state;state=reduce(state,KeyEvent{Key::next}).state;state=reduce(state,KeyEvent{Key::activate}).state;}
  else if(mode!="normal"&&mode!="menu")throw std::invalid_argument("unknown mode");
  const auto scene=workspace(state,960,528);
  const std::filesystem::path dir=argv[1];std::filesystem::create_directories(dir);
  {std::ofstream f(dir/"workspace.json");write_json(f,scene);f.close();if(!f)throw std::runtime_error("JSON close failed");}
  {std::ofstream f(dir/"workspace.svg");write_svg(f,scene);f.close();if(!f)throw std::runtime_error("SVG close failed");}
  {std::ofstream f(dir/"workspace.ppm",std::ios::binary);write_ppm(f,rasterize(scene));f.close();if(!f)throw std::runtime_error("PPM close failed");}
  std::cout<<"SIS Display List + SVG + PPM: "<<dir<<'\n';
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
