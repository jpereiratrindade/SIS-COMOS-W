// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/core.hpp"
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
using namespace sis::graph;
namespace {
void show(const State& s) {
    std::cout << "\nCOMOS / GRAPH-EXP00-A [text representation]\n"
              << "size=" << s.size.w << 'x' << s.size.h << " focus=" << name(s.focus)
              << " overlay=" << name(s.overlay) << '\n';
    if(s.overlay==Overlay::menu) {
        for(std::size_t i=0;i<operations.size();++i)
            std::cout << (i==s.menu_index?"> ":"  ") << name(operations[i]) << '\n';
    }
    if(s.pending) std::cout << "Confirm request " << name(*s.pending) << "? yes/no\n";
}
void apply(State& s, const Event& e) {
    const auto t=reduce(s,e); s=t.state;
    if(t.request) std::cout << "REQUEST ONLY (not executed or authorized): " << name(t.request->operation) << '\n';
}
}
int main(int argc,char** argv) {
    auto s=initial();
    if(argc==2 && std::string_view(argv[1])=="--self-demo") {
        for(auto k:{Key::menu,Key::escape,Key::menu,Key::next,Key::next,Key::activate,Key::no}) apply(s,KeyEvent{k});
        show(s); return invariant(s) && s.overlay==Overlay::none?0:1;
    }
    if(argc!=1) { std::cerr<<"usage: sis-graph-demo [--self-demo]\n"; return 2; }
    std::cout<<"Commands: menu, esc, next, prev, enter, yes, no, blur, click X Y, resize W H, quit\n";
    show(s);
    std::string line;
    while(std::cout<<"graph> " && std::getline(std::cin,line)) {
        std::istringstream input(line); std::string cmd, extra; input>>cmd;
        if(cmd=="quit") break;
        if(cmd=="menu") apply(s,KeyEvent{Key::menu});
        else if(cmd=="esc") apply(s,KeyEvent{Key::escape});
        else if(cmd=="next") apply(s,KeyEvent{Key::next});
        else if(cmd=="prev") apply(s,KeyEvent{Key::previous});
        else if(cmd=="enter") apply(s,KeyEvent{Key::activate});
        else if(cmd=="yes") apply(s,KeyEvent{Key::yes});
        else if(cmd=="no") apply(s,KeyEvent{Key::no});
        else if(cmd=="blur") apply(s,FocusLost{});
        else if(cmd=="click" || cmd=="resize") {
            int a{},b{}; if(!(input>>a>>b) || input>>extra) { std::cout<<"Invalid coordinates\n"; continue; }
            if(cmd=="click") { apply(s,PointerDown{{a,b}}); apply(s,PointerUp{{a,b}}); }
            else apply(s,Resize{{a,b}});
        } else { std::cout<<"Unknown command; no action\n"; continue; }
        if(!invariant(s)) return 1;
        show(s);
    }
}
