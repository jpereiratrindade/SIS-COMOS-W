#include "sis/graph/command_console.hpp"
#include <chrono>
#include <iostream>
#include <thread>
using namespace sis::graph;
int main(){CommandConsole c; auto run=[&](const char* text){c.type(text);c.submit();for(int i=0;i<400&&c.busy();++i){c.pump();std::this_thread::sleep_for(std::chrono::milliseconds(5));}return !c.busy();};if(!run("printf 'SIS_REAL_OUTPUT\\n'" )||c.view().find("SIS_REAL_OUTPUT\n")==std::string::npos)return 1;if(!run("cd /tmp")||!run("pwd")||c.view().find("\n/tmp\n")==std::string::npos)return 2;if(!run("exit 7")||c.view().find("[exit 7]")==std::string::npos)return 3;c.type("sleep 30");c.submit();c.interrupt();for(int i=0;i<400&&c.busy();++i){c.pump();std::this_thread::sleep_for(std::chrono::milliseconds(5));}if(c.busy())return 4;std::cout<<"4 command console checks passed\n";}
