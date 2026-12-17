// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/session.hpp"
#include <stdexcept>
#include <utility>
namespace sis::graph {
namespace { void check(Size s){if(s.w<288||s.h<198||s.w>max_dimension||s.h>max_dimension)throw std::invalid_argument("unsupported surface extent");} }
Session::Session(Size s):size_(s),state_(initial(cells(s.w,s.h))),desktop_(desktop_initial(s)){check(s);}
void Session::dispatch(const Event& event){auto t=reduce(state_,event);if(!invariant(t.state))throw std::logic_error("invalid session state");dirty_=dirty_||t.state!=state_;state_=t.state;if(t.request){request_=t.request;++requests_;status_="REQUEST: "+std::string(name(t.request->operation));dirty_=true;}}
void Session::resize(Size s){check(s);if(s==size_)return;cancel();size_=s;dispatch(Resize{cells(s.w,s.h)});desktop_resize(desktop_,s);dirty_=true;}
void Session::key(SessionKey k){if(k==SessionKey::menu||k==SessionKey::escape){desktop_cancel(desktop_);capture_=false;}
 if(k==SessionKey::resources||k==SessionKey::research||k==SessionKey::console||k==SessionKey::cycle){if(state_.overlay!=Overlay::none)return;capture_=false;if(k==SessionKey::cycle)window_cycle(desktop_);else (void)window_open(desktop_,k==SessionKey::resources?WindowKind::resources:k==SessionKey::research?WindowKind::research:WindowKind::console);dirty_=true;return;}
 switch(k){case SessionKey::menu:dispatch(KeyEvent{Key::menu});break;case SessionKey::escape:dispatch(KeyEvent{Key::escape});break;case SessionKey::next:dispatch(KeyEvent{Key::next});break;case SessionKey::previous:dispatch(KeyEvent{Key::previous});break;case SessionKey::activate:dispatch(KeyEvent{Key::activate});break;case SessionKey::yes:dispatch(KeyEvent{Key::yes});break;case SessionKey::no:dispatch(KeyEvent{Key::no});break;default:break;}}
void Session::down(Point p){if(state_.overlay==Overlay::none&&p.y>=desktop_bar){capture_=true;desktop_down(desktop_,p);dirty_=true;}else{capture_=false;dispatch(PointerDown{pointer_cell(p.x,p.y)});}}
void Session::motion(Point p){if(capture_&&desktop_.grab){const auto before=desktop_.stack.back().frame;desktop_motion(desktop_,p);dirty_=dirty_||desktop_.stack.back().frame!=before;}}
void Session::up(Point p){if(capture_){desktop_up(desktop_,p);capture_=false;dirty_=true;}else dispatch(PointerUp{pointer_cell(p.x,p.y)});}
void Session::cancel(){desktop_cancel(desktop_);capture_=false;dispatch(FocusLost{});}
void Session::report(std::string text){status_=std::move(text);dirty_=true;}
void Session::restart_workspace(){state_=initial(cells(size_.w,size_.h));desktop_=desktop_initial(size_);capture_=false;request_.reset();report("Workspace restarted (local)");}
Scene Session::scene(std::string_view console) const{return desktop_scene(desktop_,state_,status_,console);}
}
