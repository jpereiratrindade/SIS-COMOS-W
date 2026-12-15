// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/lifecycle.hpp"
#include "sis/graph/session.hpp"
#include <iostream>
#include <stdexcept>
#include <string_view>
using namespace sis::graph;
namespace {
void require(bool b){if(!b)throw std::runtime_error("lifecycle invariant failed");}
void select(Session& s, Operation op){
    s.key(SessionKey::menu);
    for(std::size_t i=0;i<static_cast<std::size_t>(op);++i)s.key(SessionKey::next);
    s.key(SessionKey::activate);
}
void click(Session& s,Point p){s.down(p);s.up(p);}
void confirmation(){
    for(auto op:{Operation::restart_workspace,Operation::return_console,Operation::reboot_system,Operation::power_off}){
        Session s;
        select(s,op); require(s.state().pending==op&&!s.take_request());
        s.key(SessionKey::activate);require(!s.take_request());
        s.key(SessionKey::no);require(!s.take_request()&&s.state().overlay==Overlay::none);
        select(s,op);s.cancel();s.key(SessionKey::yes);require(!s.take_request());
        select(s,op);s.resize({800,600});s.key(SessionKey::yes);require(!s.take_request());
        select(s,op);s.key(SessionKey::yes);require(s.take_request()==Request{op});
        s.key(SessionKey::yes);require(!s.take_request());
        // Pointer selection and confirmation share the same reducer.
        click(s,{10,10});click(s,{10,(static_cast<int>(op)+1)*cell_height+3});
        require(s.state().pending==op&&!s.take_request());
        auto r=layout(s.state()).yes;
        click(s,{r.x*cell_width+2,r.y*cell_height+2});
        require(s.take_request()==Request{op}&&!s.take_request());
    }
}
void contract(){
    for(auto op:operations)require(!seat_exit_code(op,false));
    require(!seat_exit_code(Operation::inspect_system,true));
    require(!seat_exit_code(Operation::inspect_display,true));
    require(seat_exit_code(Operation::restart_workspace,true)==40);
    require(seat_exit_code(Operation::return_console,true)==41);
    require(seat_exit_code(Operation::reboot_system,true)==42);
    require(seat_exit_code(Operation::power_off,true)==43);
    require(!seat_exit_code(static_cast<Operation>(255),true));
}
void session(){
    Session s; s.key(SessionKey::resources);require(s.desktop().stack.size()==4);
    select(s,Operation::inspect_display);require(s.take_request()==Request{Operation::inspect_display});
    s.report("Wayland / surface 960 x 528 / CPU");require(s.dirty()&&!s.take_request());
    select(s,Operation::restart_workspace);s.key(SessionKey::yes);
    require(s.take_request()==Request{Operation::restart_workspace});s.restart_workspace();
    require(s.desktop().stack.size()==3&&s.state().overlay==Overlay::none&&s.dirty()&&!s.take_request());
    require(s.status()=="Workspace restarted (local)");
    require(desktop_invariant(s.desktop()));
    // At the minimum supported extent, the entire menu is still reachable.
    s.resize({288,198});s.key(SessionKey::menu);const auto l=layout(s.state());
    for(auto r:l.menu_items)require(r.x>=0&&r.y>=0&&r.x+r.w<=s.state().size.w&&r.y+r.h<=s.state().size.h);
    require(s.scene().width==288);
}
}
int main(int argc,char** argv){try{if(argc!=2)return 2;std::string_view c=argv[1];if(c=="confirmation")confirmation();else if(c=="contract")contract();else if(c=="session")session();else return 2;return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
