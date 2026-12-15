// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/windows.hpp"
#include "sis/graph/presentation.hpp"
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/keysym.h>
#include <array>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string>

namespace {
using namespace sis::graph;
struct DisplayCloser {void operator()(Display* d) const {if(d)XCloseDisplay(d);}};
struct ImageCloser {void operator()(XImage* i) const {if(i)XDestroyImage(i);}};
unsigned long pack(unsigned v,unsigned long mask){if(!mask)return 0;unsigned shift=0;while((mask&1UL)==0){mask>>=1;++shift;}return ((static_cast<unsigned long>(v)*mask+127)/255)<<shift;}
class WindowHost {
 std::unique_ptr<Display,DisplayCloser> display{XOpenDisplay(nullptr)};
 int screen{};Window win{};GC gc{};Atom wm_delete{},wm_protocols{},smoke_end{};
 int width=960,height=528;State state=initial(cells(width,height));std::string status;
 bool desktop_mode=false, desktop_capture=false; Desktop desktop=desktop_initial({width,height});
 unsigned requests=0,opens=0,closes=0;bool running=true,dirty=true;
 std::unique_ptr<XImage,ImageCloser> cached;
 FrameHistory frames;
 void dispatch(const Event& e){const auto before=state.overlay;auto t=reduce(state,e);if(!invariant(t.state))throw std::runtime_error("invalid reducer state");dirty=dirty||t.state!=state;state=t.state;
  if(before!=state.overlay){if(state.overlay==Overlay::menu)++opens;if(before==Overlay::menu)++closes;}
  if(t.request){++requests;status="REQUEST: "+std::string(name(t.request->operation));dirty=true;std::cout<<status<<" (not executed)"<<std::endl;}}
 void draw(bool expose){auto* d=display.get();Rect region{};
  if(dirty||!cached){const auto damage=frames.submit(rasterize(desktop_mode?desktop_scene(desktop,state,status):workspace(state,width,height,status)));const auto& img=*frames.latest();auto* visual=DefaultVisual(d,screen);
   if(visual->c_class!=TrueColor)throw std::runtime_error("TrueColor display required");
   region=damage.bounds;
   if(!cached||cached->width!=width||cached->height!=height){
    std::unique_ptr<XImage,ImageCloser> xi(XCreateImage(d,visual,static_cast<unsigned>(DefaultDepth(d,screen)),ZPixmap,0,nullptr,static_cast<unsigned>(width),static_cast<unsigned>(height),32,0));
    if(!xi||xi->bytes_per_line<=0)throw std::runtime_error("XCreateImage failed");
    xi->data=static_cast<char*>(std::calloc(static_cast<std::size_t>(xi->bytes_per_line),static_cast<std::size_t>(height)));if(!xi->data)throw std::bad_alloc();
    cached=std::move(xi);region={0,0,width,height};
   }
   if(region.w>0&&region.h>0){
    std::array<unsigned long,256> r{},g{},b{};for(unsigned i=0;i<256;++i){r[i]=pack(i,visual->red_mask);g[i]=pack(i,visual->green_mask);b[i]=pack(i,visual->blue_mask);}
    for(int y=region.y;y<region.y+region.h;++y)for(int x=region.x;x<region.x+region.w;++x){const auto p=img.pixels[static_cast<std::size_t>(y)*static_cast<std::size_t>(width)+static_cast<std::size_t>(x)];XPutPixel(cached.get(),x,y,r[p.r]|g[p.g]|b[p.b]);}
   }
   dirty=false;
  }
  // Expose can invalidate pixels even when the scene has not changed.
  if(expose)region={0,0,width,height};
  if(region.w>0&&region.h>0){XPutImage(d,win,gc,cached.get(),region.x,region.y,region.x,region.y,static_cast<unsigned>(region.w),static_cast<unsigned>(region.h));XFlush(d);}
 }
 void key(XKeyEvent& e){const KeySym sym=XLookupKeysym(&e,0);if((e.state&ControlMask)&&sym==XK_q){running=false;return;}if(desktop_mode&&state.overlay==Overlay::none){
  if(sym==XK_F2||sym==XK_F3||sym==XK_F4){(void)window_open(desktop,sym==XK_F2?WindowKind::resources:sym==XK_F3?WindowKind::research:WindowKind::console);desktop_capture=false;dirty=true;return;}
  if(sym==XK_F6){window_cycle(desktop);desktop_capture=false;dirty=true;return;}}
  if(desktop_mode&&(sym==XK_F1||sym==XK_Escape)){desktop_cancel(desktop);desktop_capture=false;}
  std::optional<Key> k;
  switch(sym){case XK_F1:k=Key::menu;break;case XK_Escape:k=Key::escape;break;case XK_Tab:k=(e.state&ShiftMask)?Key::previous:Key::next;break;case XK_Down:k=Key::next;break;case XK_Up:k=Key::previous;break;case XK_Return:case XK_KP_Enter:k=Key::activate;break;case XK_y:k=Key::yes;break;case XK_n:k=Key::no;break;default:break;}if(k)dispatch(KeyEvent{*k});}
 void send_click(int x,int y){for(int type:{ButtonPress,ButtonRelease}){XEvent ev{};ev.xbutton.type=type;ev.xbutton.display=display.get();ev.xbutton.window=win;ev.xbutton.root=RootWindow(display.get(),screen);ev.xbutton.button=Button1;ev.xbutton.x=x;ev.xbutton.y=y;ev.xbutton.same_screen=True;XSendEvent(display.get(),win,False,type==ButtonPress?ButtonPressMask:ButtonReleaseMask,&ev);}}
 void send_key(KeySym sym){XEvent ev{};ev.xkey.type=KeyPress;ev.xkey.display=display.get();ev.xkey.window=win;ev.xkey.root=RootWindow(display.get(),screen);ev.xkey.keycode=XKeysymToKeycode(display.get(),sym);ev.xkey.same_screen=True;XSendEvent(display.get(),win,False,KeyPressMask,&ev);}
 void enqueue_smoke(){for(int i=0;i<10;++i){send_click(10,10);send_click(10,10);}send_key(XK_F1);send_key(XK_Return);send_key(XK_F1);send_key(XK_Down);send_key(XK_Down);send_key(XK_Return);send_key(XK_n);if(desktop_mode){send_key(XK_F2);send_key(XK_F6);
  // The default 960x528 console title bar, followed by a pointer drag.
  XEvent press{};press.xbutton.type=ButtonPress;press.xbutton.display=display.get();press.xbutton.window=win;press.xbutton.root=RootWindow(display.get(),screen);press.xbutton.button=Button1;press.xbutton.x=362;press.xbutton.y=362;press.xbutton.same_screen=True;XSendEvent(display.get(),win,False,ButtonPressMask,&press);
  XEvent motion{};motion.xmotion.type=MotionNotify;motion.xmotion.display=display.get();motion.xmotion.window=win;motion.xmotion.root=RootWindow(display.get(),screen);motion.xmotion.state=Button1Mask;motion.xmotion.x=337;motion.xmotion.y=342;motion.xmotion.same_screen=True;XSendEvent(display.get(),win,False,ButtonMotionMask,&motion);
  press.xbutton.type=ButtonRelease;press.xbutton.x=337;press.xbutton.y=342;XSendEvent(display.get(),win,False,ButtonReleaseMask,&press);}XEvent ev{};ev.xclient.type=ClientMessage;ev.xclient.display=display.get();ev.xclient.window=win;ev.xclient.message_type=smoke_end;ev.xclient.format=32;XSendEvent(display.get(),win,False,0,&ev);XFlush(display.get());}
 public:
 explicit WindowHost(bool mode):desktop_mode(mode){if(!display)throw std::runtime_error("No X display; use graphical session with X11/XWayland or sis-graph-export");auto* d=display.get();screen=DefaultScreen(d);win=XCreateSimpleWindow(d,RootWindow(d,screen),0,0,static_cast<unsigned>(width),static_cast<unsigned>(height),0,0,WhitePixel(d,screen));if(!win)throw std::runtime_error("window creation failed");gc=XCreateGC(d,win,0,nullptr);if(!gc)throw std::runtime_error("GC creation failed");XStoreName(d,win,desktop_mode?"SIS-GRAPH / Window System":"SIS-GRAPH / COMOS");XSelectInput(d,win,ExposureMask|StructureNotifyMask|KeyPressMask|ButtonPressMask|ButtonReleaseMask|ButtonMotionMask|FocusChangeMask);
  wm_delete=XInternAtom(d,"WM_DELETE_WINDOW",False);wm_protocols=XInternAtom(d,"WM_PROTOCOLS",False);smoke_end=XInternAtom(d,"SIS_GRAPH_SMOKE_END",False);XSetWMProtocols(d,win,&wm_delete,1);
  XSizeHints hints{};hints.flags=PMinSize|PMaxSize;hints.min_width=288;hints.min_height=198;hints.max_width=max_dimension;hints.max_height=max_dimension;XSetWMNormalHints(d,win,&hints);XMapWindow(d,win);XFlush(d);}
 ~WindowHost(){if(gc)XFreeGC(display.get(),gc);if(win)XDestroyWindow(display.get(),win);}
 int run(bool smoke){auto* d=display.get();bool injected=false;bool smoke_pass=false;while(running){XEvent e{};XNextEvent(d,&e);bool paint=false;switch(e.type){case MapNotify:if(smoke&&!injected){injected=true;enqueue_smoke();}break;
 case Expose:paint=e.xexpose.count==0;break;case ConfigureNotify:{const int w=e.xconfigure.width,h=e.xconfigure.height;if(w!=width||h!=height){if(w<1||h<1||w>max_dimension||h>max_dimension)throw std::runtime_error("unsupported window dimensions");width=w;height=h;dispatch(Resize{cells(w,h)});desktop_resize(desktop,{w,h});desktop_capture=false;dirty=true;paint=true;}break;}
 case ButtonPress:if(e.xbutton.button==Button1){if(desktop_mode&&state.overlay==Overlay::none&&e.xbutton.y>=desktop_bar){desktop_capture=true;desktop_down(desktop,{e.xbutton.x,e.xbutton.y});dirty=true;}else{desktop_capture=false;dispatch(PointerDown{pointer_cell(e.xbutton.x,e.xbutton.y)});}}break;
 case MotionNotify:if(desktop_mode&&desktop_capture&&desktop.grab){const auto before=desktop.stack.back().frame;desktop_motion(desktop,{e.xmotion.x,e.xmotion.y});dirty=dirty||desktop.stack.back().frame!=before;}break;
 case ButtonRelease:if(e.xbutton.button==Button1){if(desktop_mode&&desktop_capture){desktop_up(desktop,{e.xbutton.x,e.xbutton.y});desktop_capture=false;dirty=true;}else dispatch(PointerUp{pointer_cell(e.xbutton.x,e.xbutton.y)});}break;
 case FocusOut:desktop_cancel(desktop);desktop_capture=false;dispatch(FocusLost{});break;case KeyPress:key(e.xkey);break;
 case ClientMessage:if(e.xclient.message_type==wm_protocols&&static_cast<Atom>(e.xclient.data.l[0])==wm_delete)running=false;else if(smoke&&e.xclient.message_type==smoke_end){smoke_pass=opens==12&&closes==12&&requests==1&&state.overlay==Overlay::none&&(!desktop_mode||(desktop.stack.size()==4&&desktop_invariant(desktop)&&desktop.stack.back().kind==WindowKind::console&&desktop.stack.back().frame.x==327&&desktop.stack.back().frame.y==334&&!desktop.grab));running=false;}break;
 case DestroyNotify:win=0;running=false;break;default:break;}
 if(running&&(paint||dirty))draw(paint);}
 if(smoke){std::cout<<"X11 event smoke: opens="<<opens<<" closes="<<closes<<" requests="<<requests<<'\n';return smoke_pass?0:1;}return 0;}
};
}
int main(int argc,char** argv){bool desktop=false,smoke=false;for(int i=1;i<argc;++i){const std::string arg=argv[i];if(arg=="--desktop")desktop=true;else if(arg=="--smoke")smoke=true;else{std::cerr<<"usage: sis-graph-window [--desktop] [--smoke]\n";return 2;}}try{WindowHost host(desktop);return host.run(smoke);}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
