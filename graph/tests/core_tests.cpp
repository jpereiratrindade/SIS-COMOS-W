// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/core.hpp"
#include <cstdlib>
#include <iostream>
#include <limits>
#include <random>
#include <string_view>
#include <vector>
using namespace sis::graph;
#define CHECK(expr) do { if(!(expr)) { std::cerr<<__FILE__<<':'<<__LINE__<<": "<<#expr<<'\n'; std::exit(1); } } while(false)
namespace {
Transition step(State& s, Event e) { auto t=reduce(s,e); s=t.state; CHECK(invariant(s)); return t; }
Transition key(State& s, Key k) { return step(s,KeyEvent{k}); }
Transition click(State& s, Point p) { CHECK(!step(s,PointerDown{p}).request); return step(s,PointerUp{p}); }
void menu() {
    auto s=initial();
    for(int i=0;i<1000;++i) {
        CHECK(!click(s,{1,0}).request); CHECK(s.overlay==Overlay::menu);
        CHECK(!click(s,{1,0}).request); CHECK(s.overlay==Overlay::none);
        key(s,Key::menu); CHECK(s.overlay==Overlay::menu);
        key(s,Key::escape); CHECK(s.overlay==Overlay::none);
        key(s,Key::menu); CHECK(s.overlay==Overlay::menu);
        const auto r=click(s,{1,1}); CHECK(r.request==Request{Operation::inspect_system});
        CHECK(s.overlay==Overlay::none);
    }
}
void focus() {
    auto s=initial(); click(s,{30,22}); CHECK(s.focus==Focus::terminal);
    key(s,Key::menu); key(s,Key::escape); CHECK(s.focus==Focus::terminal);
    key(s,Key::menu); key(s,Key::previous); CHECK(s.menu_index==operations.size()-1);
    key(s,Key::next); CHECK(s.menu_index==0);
    click(s,{30,2}); CHECK(s.overlay==Overlay::none); CHECK(s.focus==Focus::terminal);
    click(s,{30,2}); CHECK(s.focus==Focus::research);
    key(s,Key::menu); step(s,FocusLost{}); CHECK(s.overlay==Overlay::none);
    key(s,Key::next); CHECK(s.focus==Focus::terminal);
}
void pointer() {
    auto s=initial(); step(s,PointerUp{{1,0}}); CHECK(s.overlay==Overlay::none);
    step(s,PointerDown{{1,0}}); step(s,PointerUp{{30,2}}); CHECK(s.overlay==Overlay::none);
    step(s,PointerDown{{1,0}}); step(s,FocusLost{}); step(s,PointerUp{{1,0}}); CHECK(s.overlay==Overlay::none);
    click(s,{1,0}); step(s,PointerDown{{1,1}}); key(s,Key::escape);
    CHECK(!step(s,PointerUp{{1,1}}).request);
    click(s,{1,0}); step(s,PointerDown{{1,1}}); step(s,Resize{{100,40}});
    CHECK(!step(s,PointerUp{{1,1}}).request);
}
void geometry() {
    auto s=initial();
    for(auto size:{Size{24,9},Size{80,24},Size{4096,4096},Size{0,-1},Size{99999,1}}) {
        step(s,Resize{size}); key(s,Key::menu);
        const auto l=layout(s);
        for(auto r:{l.menu_button,l.resources,l.research,l.terminal,l.overlay,l.yes,l.no}) {
            CHECK(r.x>=0 && r.y>=0 && r.w>=0 && r.h>=0);
            CHECK(r.x+r.w<=s.size.w && r.y+r.h<=s.size.h);
        }
        CHECK(hit(s,{std::numeric_limits<int>::min(),std::numeric_limits<int>::max()})==Target::none);
        if(s.size.w<24 || s.size.h<9) CHECK(s.overlay==Overlay::none);
    }
}
void authority() {
    auto s=initial(); CHECK(!key(s,Key::yes).request);
    for(auto op:{Operation::return_console,Operation::restart_workspace,Operation::reboot_system,Operation::power_off}) {
        const int row=static_cast<int>(op)+1;
        key(s,Key::menu); CHECK(!click(s,{1,row}).request); CHECK(s.pending==op);
        CHECK(!key(s,Key::activate).request); CHECK(!key(s,Key::menu).request);
        CHECK(!key(s,Key::no).request); CHECK(s.overlay==Overlay::none);
        key(s,Key::menu); click(s,{1,row}); step(s,FocusLost{}); CHECK(!key(s,Key::yes).request);
        key(s,Key::menu); click(s,{1,row}); CHECK(key(s,Key::yes).request==Request{op});
        CHECK(!key(s,Key::yes).request); CHECK(s.overlay==Overlay::none);
        key(s,Key::menu); click(s,{1,row}); auto l=layout(s);
        CHECK(click(s,{l.no.x,l.no.y}).request==std::nullopt);
        key(s,Key::menu); click(s,{1,row}); l=layout(s);
        CHECK(click(s,{l.yes.x,l.yes.y}).request==Request{op});
    }
}
void replay() {
    std::mt19937 rng(20261215U); std::vector<Event> trace;
    for(int i=0;i<100000;++i) {
        const auto x=static_cast<int>(rng()%120)-20, y=static_cast<int>(rng()%50)-10;
        switch(rng()%5) {
            case 0:trace.emplace_back(KeyEvent{static_cast<Key>(rng()%7)});break;
            case 1:trace.emplace_back(PointerDown{{x,y}});break;
            case 2:trace.emplace_back(PointerUp{{x,y}});break;
            case 3:trace.emplace_back(Resize{{x,y}});break;
            default:trace.emplace_back(FocusLost{});break;
        }
    }
    auto a=initial(), b=initial();
    for(const auto& e:trace) {
        auto old=a; auto ta=step(a,e); auto tb=step(b,e); CHECK(ta==tb);
        if(ta.request && ta.request->operation!=Operation::inspect_system && ta.request->operation!=Operation::inspect_display) {
            CHECK(old.overlay==Overlay::confirm && old.pending==ta.request->operation);
            if(auto k=std::get_if<KeyEvent>(&e)) CHECK(k->key==Key::yes);
            else { CHECK(std::holds_alternative<PointerUp>(e)); CHECK(old.pressed==Target::confirm_yes); }
        }
    }
}
}
int main(int argc,char** argv) {
    CHECK(argc==2); const std::string_view test=argv[1];
    if(test=="menu") menu(); else if(test=="focus") focus(); else if(test=="pointer") pointer();
    else if(test=="geometry") geometry(); else if(test=="authority") authority(); else if(test=="replay") replay();
    else return 2;
    std::cout<<test<<": OK\n";
}
