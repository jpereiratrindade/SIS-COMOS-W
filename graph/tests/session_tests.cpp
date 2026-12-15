// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/session.hpp"
#include <iostream>
#include <stdexcept>
using namespace sis::graph;
void require(bool b){if(!b)throw std::runtime_error("session invariant failed");}
int main(){try{Session s;for(int i=0;i<1000;++i){s.down({10,10});s.up({10,10});require(s.state().overlay==Overlay::menu);s.down({10,10});s.up({10,10});require(s.state().overlay==Overlay::none);}s.key(SessionKey::menu);s.key(SessionKey::activate);require(s.requests()==1&&s.status()=="REQUEST: inspect_system");s.key(SessionKey::menu);s.key(SessionKey::next);s.key(SessionKey::next);s.key(SessionKey::activate);require(s.state().overlay==Overlay::confirm);s.cancel();require(s.state().overlay==Overlay::none&&s.requests()==1);s.key(SessionKey::resources);require(s.desktop().stack.size()==4);auto r=s.desktop().stack.back().frame;s.down({r.x+10,r.y+10});s.motion({r.x+30,r.y+30});s.up({r.x+30,r.y+30});require(s.desktop().stack.back().frame.x!=r.x);s.resize({800,600});require(desktop_invariant(s.desktop())&&s.scene().width==800);s.clean();require(!s.dirty());s.cancel();require(!s.dirty());return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
