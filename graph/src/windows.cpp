// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/windows.hpp"
#include <algorithm>
#include <limits>
#include <stdexcept>
namespace sis::graph {
namespace {
constexpr Color bg{232,238,232}, ink{28,49,43}, dark{29,49,43}, white{255,255,255}, accent{190,217,199}, inactive{211,223,213}, edge{107,142,126};
Size bounded(Size s){return {std::clamp(s.w,1,max_dimension),std::clamp(s.h,1,max_dimension)};}
Rect area(Size s){const int top=std::min(desktop_bar,s.h-1);return {0,top,s.w,s.h-top};}
Rect fit(Rect r,Size s){const auto a=area(s);r.w=std::clamp(r.w,std::min(160,a.w),a.w);r.h=std::clamp(r.h,std::min(76,a.h),a.h);r.x=std::clamp(r.x,a.x,a.x+a.w-r.w);r.y=std::clamp(r.y,a.y,a.y+a.h-r.h);return r;}
auto find(Desktop& d,WindowId id){return std::find_if(d.stack.begin(),d.stack.end(),[id](const auto& w){return w.id==id;});}
Rect close_box(Rect r){const int h=std::min(window_title,r.h),w=std::min(24,r.w);return {r.x+r.w-w,r.y,w,h};}
Rect max_box(Rect r){const auto c=close_box(r);const int w=std::min(24,r.w-c.w);return {c.x-w,r.y,w,c.h};}
Rect resize_box(Rect r){return {r.x+std::max(0,r.w-14),r.y+std::max(0,r.h-14),std::min(14,r.w),std::min(14,r.h)};}
std::string_view title(WindowKind k){switch(k){case WindowKind::resources:return "Resources";case WindowKind::research:return "Research";case WindowKind::console:return "Console / Requests";}return "WINDOW";}
void rect(Scene& s,Rect r,Color c){rectangle(s,r.x,r.y,r.w,r.h,c);}
void text(Scene& s,Rect r,std::string_view v,Color c,int scale=1){if(r.h<7*scale+4||r.w<6*scale+6)return;label_fit(s,r.x+3,r.y+2,scale,v,c,r.w-6);}
void title_window(Scene& s,const SurfaceWindow& w,bool active,std::string_view status,std::string_view console){const auto r=w.frame;rect(s,r,edge);rect(s,{r.x+1,r.y+1,r.w-2,r.h-2},{249,250,245});const int h=std::min(window_title,r.h);rect(s,{r.x,r.y,r.w,h},active?dark:inactive);const auto c=close_box(r),m=max_box(r);text(s,{r.x+3,r.y+3,std::max(0,m.x-r.x-3),h-3},title(w.kind),active?white:ink,2);rect(s,c,active?edge:accent);text(s,c,"X",ink,2);rect(s,m,accent);text(s,m,w.restore?"-":"O",ink,2);
 const auto line=[&](int i,std::string_view v){const int y=r.y+h+6+i*18;if(y+16<r.y+r.h-14)text(s,{r.x+8,y,std::max(0,r.w-16),16},v,ink,1);};
 if(w.kind==WindowKind::resources){line(0,"/local");line(1,"/local/display");line(2,"/local/cpu");line(3,"/dev");line(4,"/sis");}
 if(w.kind==WindowKind::research){line(0,"SIS vector display list");line(1,"Representação vetorial · Informação");if(r.w>=150&&r.h>=140){rectangle(s,r.x+12,r.y+h+52,68,42,accent);circle(s,r.x+78,r.y+h+75,20,{31,108,92,160});}}
 if(w.kind==WindowKind::console){
   if(console.empty()){line(0,"Requests only / no authority");line(1,status.empty()?"F1 SYSTEM / F2 F3 F4 OPEN":status);}
   else {
     line(0,status.empty()?"Command console / user authority":status);
     const int rows=std::max(0,(r.h-h-54)/18); const auto cols=static_cast<std::size_t>(std::clamp((r.w-22)/7,1,240));
     std::vector<std::string_view> visible; auto rest=console;
     while(!rest.empty()){auto n=rest.find('\n');auto v=rest.substr(0,n);if(v.empty())visible.push_back(v);else while(!v.empty()){auto take=std::min(cols,v.size());visible.push_back(v.substr(0,take));v.remove_prefix(take);}if(n==std::string_view::npos)break;rest.remove_prefix(n+1);}
     const auto count=std::min(visible.size(),static_cast<std::size_t>(rows));for(std::size_t i=0;i<count;++i)line(1+static_cast<int>(i),visible[visible.size()-count+i]);
   }
 }
 if(!w.restore)rect(s,resize_box(r),edge);
}
int delta(int a,int b){return static_cast<int>(std::clamp(static_cast<long long>(a)-b,-8192LL,8192LL));}
}
Desktop desktop_initial(Size s){Desktop d{bounded(s),{}, {},1};for(auto k:{WindowKind::resources,WindowKind::research,WindowKind::console})(void)window_open(d,k);return d;}
bool desktop_invariant(const Desktop& d) noexcept {if(d.extent!=bounded(d.extent)||d.stack.size()>max_windows||d.next_id==0)return false;for(std::size_t i=0;i<d.stack.size();++i){const auto& w=d.stack[i];if(!w.id||w.id>=d.next_id||w.frame!=fit(w.frame,d.extent)||(w.restore&&(*w.restore!=fit(*w.restore,d.extent)||w.frame!=area(d.extent))))return false;for(std::size_t j=0;j<i;++j)if(d.stack[j].id==w.id)return false;}return !d.grab||(!d.stack.empty()&&d.stack.back().id==d.grab->id);}
std::optional<WindowId> window_open(Desktop& d,WindowKind k){if(d.stack.size()>=max_windows||d.next_id==std::numeric_limits<WindowId>::max())return {};desktop_cancel(d);const auto a=area(d.extent);Rect r{};switch(k){case WindowKind::resources:r={12,a.y+12,a.w/3,a.h*3/4};break;case WindowKind::research:r={a.w/3+20,a.y+12,a.w*2/3-36,a.h*2/3};break;case WindowKind::console:r={a.w/3+32,a.y+a.h*2/3-12,a.w*2/3-48,a.h/3};break;}
 const int shift=static_cast<int>(d.stack.size()>2?d.stack.size()-2:0)*12;r.x+=shift;r.y+=shift;const auto id=d.next_id++;d.stack.push_back({id,k,fit(r,d.extent),{}});return id;}
void window_close(Desktop& d,WindowId id){desktop_cancel(d);const auto it=find(d,id);if(it!=d.stack.end())d.stack.erase(it);}
void window_cycle(Desktop& d){desktop_cancel(d);if(d.stack.size()>1)std::rotate(d.stack.begin(),d.stack.end()-1,d.stack.end());}
void desktop_resize(Desktop& d,Size s){desktop_cancel(d);d.extent=bounded(s);for(auto& w:d.stack){if(w.restore){w.restore=fit(*w.restore,d.extent);w.frame=area(d.extent);}else w.frame=fit(w.frame,d.extent);}}
void desktop_down(Desktop& d,Point p){desktop_cancel(d);for(std::size_t i=d.stack.size();i>0;--i){if(!d.stack[i-1].frame.contains(p))continue;std::rotate(d.stack.begin()+static_cast<std::ptrdiff_t>(i-1),d.stack.begin()+static_cast<std::ptrdiff_t>(i),d.stack.end());auto& w=d.stack.back();const auto r=w.frame;std::optional<GrabKind> k;if(close_box(r).contains(p))k=GrabKind::close;else if(max_box(r).contains(p))k=GrabKind::maximize;else if(!w.restore&&resize_box(r).contains(p))k=GrabKind::resize;else if(!w.restore&&p.y-r.y<window_title)k=GrabKind::move;if(k)d.grab=Grab{w.id,*k,p,r};return;}}
void desktop_motion(Desktop& d,Point p){if(!d.grab)return;const auto g=*d.grab;auto& w=d.stack.back();auto r=g.original;const int dx=delta(p.x,g.origin.x),dy=delta(p.y,g.origin.y);if(g.kind==GrabKind::move){r.x+=dx;r.y+=dy;}else if(g.kind==GrabKind::resize){const auto a=area(d.extent);r.w=std::clamp(r.w+dx,std::min(160,a.w),a.w-r.x);r.h=std::clamp(r.h+dy,std::min(76,a.h),a.y+a.h-r.y);}else return;w.frame=fit(r,d.extent);}
void desktop_up(Desktop& d,Point p){if(!d.grab)return;const auto g=*d.grab;desktop_motion(d,p);d.grab.reset();auto& w=d.stack.back();if(g.kind==GrabKind::close&&close_box(w.frame).contains(p)){window_close(d,g.id);return;}if(g.kind==GrabKind::maximize&&max_box(w.frame).contains(p)){if(w.restore){w.frame=*w.restore;w.restore.reset();}else{w.restore=w.frame;w.frame=area(d.extent);}}}
void desktop_cancel(Desktop& d){d.grab.reset();}
Scene desktop_scene(const Desktop& d,const State& state,std::string_view status,std::string_view console){if(!desktop_invariant(d)||state.size!=cells(d.extent.w,d.extent.h)||!invariant(state))throw std::invalid_argument("desktop mismatch");Scene s{d.extent.w,d.extent.h,{}};rectangle(s,0,0,s.width,s.height,bg);rectangle(s,0,0,s.width,desktop_bar,dark);const auto g=layout(state);const auto px=[](Rect r){return Rect{r.x*cell_width,r.y*cell_height,r.w*cell_width,r.h*cell_height};};
 if(g.menu_button.w){rect(s,px(g.menu_button),state.overlay==Overlay::menu?accent:edge);text(s,px(g.menu_button),"System",ink,2);text(s,{144,0,s.width-144,22},"SIS Window System",white,2);}
 text(s,{0,22,s.width,22},"F2 RESOURCES / F3 RESEARCH / F4 CONSOLE / F6 CYCLE",white,1);
 for(std::size_t i=0;i<d.stack.size();++i)title_window(s,d.stack[i],i+1==d.stack.size(),status,console);
 if(state.overlay==Overlay::menu){rect(s,px(g.overlay),dark);for(std::size_t i=0;i<operations.size();++i){auto r=px(g.menu_items[i]);rect(s,r,i==state.menu_index?accent:dark);text(s,r,operation_label(operations[i]),i==state.menu_index?ink:white,2);}}
 if(state.overlay==Overlay::confirm){rectangle(s,0,0,s.width,s.height,{0,0,0,100});rect(s,px(g.overlay),white);text(s,px({g.overlay.x,g.overlay.y,g.overlay.w,1}),"Confirm operation?",ink,2);text(s,px({g.overlay.x,g.overlay.y+1,g.overlay.w,1}),operation_label(*state.pending),ink,2);rect(s,px(g.yes),accent);rect(s,px(g.no),inactive);text(s,px(g.yes),"Yes",ink,2);text(s,px(g.no),"No",ink,2);}
 validate(s);return s;}
}
