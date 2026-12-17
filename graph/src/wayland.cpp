// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/session.hpp"
#include "sis/graph/command_console.hpp"
#include "sis/graph/lifecycle.hpp"
#include "sis/graph/presentation.hpp"
#include "xdg-shell-client-protocol.h"
#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>
#include <xkbcommon/xkbcommon-keysyms.h>
#include <linux/input-event-codes.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <unistd.h>
#include <poll.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
using namespace sis::graph;
namespace {
struct Buffer {
    wl_buffer* handle{}; void* memory{MAP_FAILED}; std::size_t bytes{}; Size size{}; bool busy{};
    ~Buffer(){if(handle)wl_buffer_destroy(handle);if(memory!=MAP_FAILED)munmap(memory,bytes);}
    static void release(void* p,wl_buffer*){static_cast<Buffer*>(p)->busy=false;}
    static constexpr wl_buffer_listener listener{release};
};
class Host {
    wl_display* display{}; wl_registry* registry{}; wl_compositor* compositor{}; wl_shm* shm{};
    xdg_wm_base* shell{}; wl_surface* surface{}; xdg_surface* xsurface{}; xdg_toplevel* top{};
    wl_surface* cursor_surface{}; std::unique_ptr<Buffer> cursor_buffer;
    wl_seat* seat{}; wl_pointer* pointer{}; wl_keyboard* keyboard{}; wl_callback* frame{};
    xkb_context* context{}; xkb_keymap* keymap{}; xkb_state* keys{};
    std::array<std::unique_ptr<Buffer>,3> buffers{};
    Session session; CommandConsole console; FrameHistory history; Size size{960,528},pending{960,528}; Point pos{};
    bool running{true},configured{},pointer_here{},keyboard_here{},frame_pending{},smoke{},fullscreen{},failed{};
    unsigned submitted{},completed{}; bool force_damage{true};
    bool native_seat{}; int exit_code{};
    void handle_request(){
        if(!running)return;
        const auto request=session.take_request(); if(!request)return;
        const auto op=request->operation;
        std::cout<<"REQUEST: "<<name(op)<<'\n'<<std::flush;
        if(const auto code=seat_exit_code(op,native_seat)){
            exit_code=*code;running=false;return;
        }
        switch(op){
            case Operation::inspect_system:{
                struct utsname u{};
                if(uname(&u)==0){auto info=std::string(u.sysname)+" "+u.release+" / "+u.machine;session.report(info);std::cout<<info<<'\n';}
                else session.report("System information unavailable");
                break;
            }
            case Operation::inspect_display:{auto info=std::string("Wayland / surface ")+std::to_string(size.w)+" x "+std::to_string(size.h)+" / CPU";session.report(info);std::cout<<info<<'\n';break;}
            case Operation::restart_workspace:session.restart_workspace();break;
            case Operation::return_console:running=false;break;
            case Operation::reboot_system:case Operation::power_off:
                session.report("Blocked: host power operations disabled");
                std::cout<<"Blocked: host power operations disabled\n";break;
        }
        std::cout<<std::flush;
    }
    std::string failure;
    template<class F> void guard(F f) noexcept {try{f();}catch(const std::exception& e){failed=true;running=false;try{failure=e.what();}catch(...){}}catch(...){failed=true;running=false;}}
    static Host& self(void* p){return *static_cast<Host*>(p);}
    static void global(void* p,wl_registry* r,uint32_t id,const char* iface,uint32_t version){auto& h=self(p);h.guard([&]{
        if(!h.compositor&&std::strcmp(iface,wl_compositor_interface.name)==0)h.compositor=static_cast<wl_compositor*>(wl_registry_bind(r,id,&wl_compositor_interface,std::min(version,4u)));
        else if(!h.shm&&std::strcmp(iface,wl_shm_interface.name)==0){h.shm=static_cast<wl_shm*>(wl_registry_bind(r,id,&wl_shm_interface,1));wl_shm_add_listener(h.shm,&shm_listener,&h);}
        else if(!h.shell&&std::strcmp(iface,xdg_wm_base_interface.name)==0){h.shell=static_cast<xdg_wm_base*>(wl_registry_bind(r,id,&xdg_wm_base_interface,1));xdg_wm_base_add_listener(h.shell,&shell_listener,&h);}
        else if(!h.seat&&std::strcmp(iface,wl_seat_interface.name)==0){h.seat=static_cast<wl_seat*>(wl_registry_bind(r,id,&wl_seat_interface,std::min(version,5u)));wl_seat_add_listener(h.seat,&seat_listener,&h);}
    });}
    static void remove(void*,wl_registry*,uint32_t){}
    static void format(void*,wl_shm*,uint32_t){}
    static constexpr wl_shm_listener shm_listener{format};
    static void ping(void*,xdg_wm_base* s,uint32_t serial){xdg_wm_base_pong(s,serial);}
    static void configure(void* p,xdg_surface* s,uint32_t serial){auto& h=self(p);xdg_surface_ack_configure(s,serial);h.guard([&]{if(h.pending!=h.size){h.session.resize(h.pending);h.size=h.pending;h.force_damage=true;}h.configured=true;});}
    static void top_configure(void* p,xdg_toplevel*,int32_t w,int32_t h,wl_array*){auto& s=self(p);s.guard([&]{if(w<0||h<0||w>max_dimension||h>max_dimension)throw std::runtime_error("unsupported compositor extent");s.pending={w?std::max(w,288):s.size.w,h?std::max(h,198):s.size.h};});}
    static void close(void* p,xdg_toplevel*){self(p).running=false;}
    static void frame_done(void* p,wl_callback* cb,uint32_t){auto& h=self(p);wl_callback_destroy(cb);h.frame=nullptr;h.frame_pending=false;++h.completed;if(h.smoke)h.running=false;}
    static void capabilities(void* p,wl_seat* seat,uint32_t caps){auto& h=self(p);h.guard([&]{
        if((caps&WL_SEAT_CAPABILITY_POINTER)&&!h.pointer){h.pointer=wl_seat_get_pointer(seat);wl_pointer_add_listener(h.pointer,&pointer_listener,&h);}
        else if(!(caps&WL_SEAT_CAPABILITY_POINTER)&&h.pointer){wl_pointer_destroy(h.pointer);h.pointer=nullptr;h.pointer_here=false;h.session.cancel();}
        if((caps&WL_SEAT_CAPABILITY_KEYBOARD)&&!h.keyboard){h.keyboard=wl_seat_get_keyboard(seat);wl_keyboard_add_listener(h.keyboard,&keyboard_listener,&h);}
        else if(!(caps&WL_SEAT_CAPABILITY_KEYBOARD)&&h.keyboard){wl_keyboard_destroy(h.keyboard);h.keyboard=nullptr;h.keyboard_here=false;h.session.cancel();}
    });}
    static void seat_name(void*,wl_seat*,const char*){}
    static void pointer_enter(void* p,wl_pointer* ptr,uint32_t serial,wl_surface* s,wl_fixed_t x,wl_fixed_t y){auto& h=self(p);h.pointer_here=s==h.surface;h.pos={wl_fixed_to_int(x),wl_fixed_to_int(y)};h.guard([&]{if(h.pointer_here)h.show_cursor(ptr,serial);});}
    static void pointer_leave(void* p,wl_pointer*,uint32_t,wl_surface*){auto& h=self(p);h.pointer_here=false;h.guard([&]{h.session.cancel();});}
    static void motion(void* p,wl_pointer*,uint32_t,wl_fixed_t x,wl_fixed_t y){auto& h=self(p);h.pos={wl_fixed_to_int(x),wl_fixed_to_int(y)};h.guard([&]{if(h.pointer_here)h.session.motion(h.pos);});}
    static void button(void* p,wl_pointer*,uint32_t,uint32_t,uint32_t b,uint32_t state){auto& h=self(p);h.guard([&]{if(h.running&&h.pointer_here&&b==BTN_LEFT){if(state==WL_POINTER_BUTTON_STATE_PRESSED)h.session.down(h.pos);else h.session.up(h.pos);h.handle_request();}});}
    static void axis(void*,wl_pointer*,uint32_t,uint32_t,wl_fixed_t){}
    static void pointer_frame(void*,wl_pointer*){}
    static void axis_source(void*,wl_pointer*,uint32_t){}
    static void axis_stop(void*,wl_pointer*,uint32_t,uint32_t){}
    static void axis_discrete(void*,wl_pointer*,uint32_t,int32_t){}
    static void key_map(void* p,wl_keyboard*,uint32_t format,int32_t fd,uint32_t len){auto& h=self(p);h.guard([&]{
        if(format!=WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1||!len||len>16*1024*1024){::close(fd);throw std::runtime_error("unsupported keymap");}
        void* m=mmap(nullptr,len,PROT_READ,MAP_PRIVATE,fd,0);::close(fd);if(m==MAP_FAILED)throw std::runtime_error("keymap mmap failed");
        const auto* text=static_cast<const char*>(m);xkb_keymap* k=nullptr;if(text[len-1]=='\0')k=xkb_keymap_new_from_string(h.context,text,XKB_KEYMAP_FORMAT_TEXT_V1,XKB_KEYMAP_COMPILE_NO_FLAGS);munmap(m,len);if(!k)throw std::runtime_error("invalid keymap");
        auto* state=xkb_state_new(k);if(!state){xkb_keymap_unref(k);throw std::runtime_error("key state failed");}if(h.keys)xkb_state_unref(h.keys);if(h.keymap)xkb_keymap_unref(h.keymap);h.keymap=k;h.keys=state;
    });}
    static void keyboard_enter(void* p,wl_keyboard*,uint32_t,wl_surface* s,wl_array*){auto& h=self(p);h.keyboard_here=s==h.surface;}
    static void keyboard_leave(void* p,wl_keyboard*,uint32_t,wl_surface*){auto& h=self(p);h.keyboard_here=false;h.guard([&]{h.session.cancel();});}
    static void modifiers(void* p,wl_keyboard*,uint32_t,uint32_t dep,uint32_t lat,uint32_t lock,uint32_t group){auto& h=self(p);if(h.keys)xkb_state_update_mask(h.keys,dep,lat,lock,0,0,group);}
    static void repeat_info(void*,wl_keyboard*,int32_t,int32_t){}
    static void key(void* p,wl_keyboard*,uint32_t,uint32_t,uint32_t code,uint32_t st){auto& h=self(p);h.guard([&]{if(!h.running||!h.keys||!h.keyboard_here||st!=WL_KEYBOARD_KEY_STATE_PRESSED||code>65527)return;
        auto sym=xkb_state_key_get_one_sym(h.keys,code+8);const auto mod=[&](const char* name){return xkb_state_mod_name_is_active(h.keys,name,XKB_STATE_MODS_EFFECTIVE)>0;};
        if((sym==XKB_KEY_q||sym==XKB_KEY_Q)&&mod(XKB_MOD_NAME_CTRL)){h.running=false;return;}
        const auto& stack=h.session.desktop().stack;
        if(h.session.state().overlay==Overlay::none&&!stack.empty()&&stack.back().kind==WindowKind::console){
            const bool ctrl=mod(XKB_MOD_NAME_CTRL); bool handled=true;
            if(ctrl&&(sym==XKB_KEY_c||sym==XKB_KEY_C))h.console.interrupt();
            else if(sym==XKB_KEY_Return||sym==XKB_KEY_KP_Enter)h.console.submit();
            else if(sym==XKB_KEY_BackSpace)h.console.backspace();
            else if(!ctrl&&!mod(XKB_MOD_NAME_ALT)&&!mod(XKB_MOD_NAME_LOGO)){char buf[16]{};int n=xkb_state_key_get_utf8(h.keys,code+8,buf,sizeof buf);if(n==1&&buf[0]>=32&&buf[0]<=126)h.console.type(std::string_view(buf,1));else handled=false;}
            else handled=false;
            if(handled){h.force_damage=true;return;}
        }
        switch(sym){case XKB_KEY_F1:h.session.key(SessionKey::menu);break;case XKB_KEY_F2:h.session.key(SessionKey::resources);break;case XKB_KEY_F3:h.session.key(SessionKey::research);break;case XKB_KEY_F4:h.session.key(SessionKey::console);break;case XKB_KEY_F6:h.session.key(SessionKey::cycle);break;case XKB_KEY_Escape:h.session.key(SessionKey::escape);break;case XKB_KEY_Tab:h.session.key(mod(XKB_MOD_NAME_SHIFT)?SessionKey::previous:SessionKey::next);break;case XKB_KEY_ISO_Left_Tab:case XKB_KEY_Up:h.session.key(SessionKey::previous);break;case XKB_KEY_Down:h.session.key(SessionKey::next);break;case XKB_KEY_Return:case XKB_KEY_KP_Enter:h.session.key(SessionKey::activate);break;case XKB_KEY_y:case XKB_KEY_Y:h.session.key(SessionKey::yes);break;case XKB_KEY_n:case XKB_KEY_N:h.session.key(SessionKey::no);break;default:break;}h.handle_request();
    });}
    static constexpr wl_registry_listener registry_listener{global,remove};
    static constexpr xdg_wm_base_listener shell_listener{ping};
    static constexpr xdg_surface_listener surface_listener{configure};
    static constexpr xdg_toplevel_listener top_listener=[] {xdg_toplevel_listener l{};l.configure=top_configure;l.close=close;return l;}();
    static constexpr wl_seat_listener seat_listener{capabilities,seat_name};
    static constexpr wl_pointer_listener pointer_listener=[] {wl_pointer_listener l{};l.enter=pointer_enter;l.leave=pointer_leave;l.motion=motion;l.button=button;l.axis=axis;l.frame=pointer_frame;l.axis_source=axis_source;l.axis_stop=axis_stop;l.axis_discrete=axis_discrete;return l;}();
    static constexpr wl_keyboard_listener keyboard_listener{key_map,keyboard_enter,keyboard_leave,key,modifiers,repeat_info};
    static constexpr wl_callback_listener frame_listener{frame_done};
    std::unique_ptr<Buffer> make_buffer(Size extent,uint32_t format=WL_SHM_FORMAT_XRGB8888){auto b=std::make_unique<Buffer>();b->size=extent;b->bytes=static_cast<std::size_t>(extent.w)*extent.h*4;int fd=memfd_create("sis-graph-frame",MFD_CLOEXEC);if(fd<0)throw std::runtime_error("memfd_create failed");
        if(ftruncate(fd,static_cast<off_t>(b->bytes))<0){::close(fd);throw std::runtime_error("buffer truncate failed");}b->memory=mmap(nullptr,b->bytes,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);if(b->memory==MAP_FAILED){::close(fd);throw std::runtime_error("buffer mmap failed");}auto* pool=wl_shm_create_pool(shm,fd,static_cast<int>(b->bytes));::close(fd);if(!pool)throw std::runtime_error("pool creation failed");b->handle=wl_shm_pool_create_buffer(pool,0,extent.w,extent.h,extent.w*4,format);wl_shm_pool_destroy(pool);if(!b->handle)throw std::runtime_error("buffer creation failed");wl_buffer_add_listener(b->handle,&Buffer::listener,b.get());return b;}
    void show_cursor(wl_pointer* ptr,uint32_t serial){
        if(!cursor_surface){cursor_surface=wl_compositor_create_surface(compositor);if(!cursor_surface)throw std::runtime_error("cursor surface failed");cursor_buffer=make_buffer({16,24},WL_SHM_FORMAT_ARGB8888);auto* px=static_cast<uint32_t*>(cursor_buffer->memory);std::fill_n(px,16*24,0u);
            for(int y=0;y<18;++y)for(int x=0;x<=std::min(y/2,8);++x)px[y*16+x]=(x==0||x==std::min(y/2,8)||y==17)?0xff17231fu:0xfff5f7f2u;
            wl_surface_attach(cursor_surface,cursor_buffer->handle,0,0);wl_surface_damage(cursor_surface,0,0,16,24);wl_surface_commit(cursor_surface);}
        wl_pointer_set_cursor(ptr,serial,cursor_surface,0,0);
    }
    void draw(){if(!configured||frame_pending||(!session.dirty()&&!force_damage))return;
        auto it=std::find_if(buffers.begin(),buffers.end(),[](const auto& b){return !b||!b->busy;});if(it==buffers.end())return;
        const auto damage=history.submit(rasterize(session.scene(console.view())));const auto& img=*history.latest();session.clean();if(!force_damage&&!damage.changed)return;
        if(!*it||(*it)->size!=size)*it=make_buffer(size);auto& b=**it;auto* pixels=static_cast<uint32_t*>(b.memory);
        // Each available buffer may contain an older frame. Always populate it completely;
        // damage refers to the preceding surface commit, not the buffer's own history.
        for(std::size_t i=0;i<img.pixels.size();++i){auto c=img.pixels[i];pixels[i]=0xff000000u|(uint32_t(c.r)<<16)|(uint32_t(c.g)<<8)|uint32_t(c.b);}
        const Rect r=force_damage?Rect{0,0,size.w,size.h}:damage.bounds;force_damage=false;
        wl_surface_attach(surface,b.handle,0,0);if(wl_proxy_get_version(reinterpret_cast<wl_proxy*>(surface))>=4)wl_surface_damage_buffer(surface,r.x,r.y,r.w,r.h);else wl_surface_damage(surface,r.x,r.y,r.w,r.h);
        frame=wl_surface_frame(surface);if(!frame)throw std::runtime_error("frame callback creation failed");wl_callback_add_listener(frame,&frame_listener,this);b.busy=true;frame_pending=true;wl_surface_commit(surface);++submitted;
    }
public:
    explicit Host(bool sm,bool full,bool native):smoke(sm),fullscreen(full),native_seat(native){}
    ~Host(){if(frame)wl_callback_destroy(frame);if(pointer)wl_pointer_destroy(pointer);if(keyboard)wl_keyboard_destroy(keyboard);if(seat)wl_seat_destroy(seat);if(top)xdg_toplevel_destroy(top);if(xsurface)xdg_surface_destroy(xsurface);if(surface)wl_surface_destroy(surface);if(cursor_surface)wl_surface_destroy(cursor_surface);cursor_buffer.reset();for(auto& b:buffers)b.reset();if(shell)xdg_wm_base_destroy(shell);if(shm)wl_shm_destroy(shm);if(compositor)wl_compositor_destroy(compositor);if(registry)wl_registry_destroy(registry);if(display)wl_display_disconnect(display);if(keys)xkb_state_unref(keys);if(keymap)xkb_keymap_unref(keymap);if(context)xkb_context_unref(context);}
    int run(){context=xkb_context_new(XKB_CONTEXT_NO_FLAGS);if(!context)throw std::runtime_error("xkb context failed");display=wl_display_connect(nullptr);if(!display)throw std::runtime_error("no Wayland compositor; check WAYLAND_DISPLAY and XDG_RUNTIME_DIR");registry=wl_display_get_registry(display);wl_registry_add_listener(registry,&registry_listener,this);if(wl_display_roundtrip(display)<0||failed||!compositor||!shm||!shell)throw std::runtime_error("Wayland globals unavailable");surface=wl_compositor_create_surface(compositor);xsurface=xdg_wm_base_get_xdg_surface(shell,surface);xdg_surface_add_listener(xsurface,&surface_listener,this);top=xdg_surface_get_toplevel(xsurface);xdg_toplevel_add_listener(top,&top_listener,this);xdg_toplevel_set_title(top,"SIS-GRAPH / Native Wayland");xdg_toplevel_set_app_id(top,"org.sis.comos.graph");xdg_toplevel_set_min_size(top,288,198);xdg_toplevel_set_max_size(top,max_dimension,max_dimension);if(fullscreen)xdg_toplevel_set_fullscreen(top,nullptr);wl_surface_commit(surface);
        const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(15);
        while(running){if(wl_display_dispatch_pending(display)<0)throw std::runtime_error("Wayland dispatch failed");if(!running)break;if(console.pump())force_damage=true;draw();
            while(wl_display_prepare_read(display)!=0){if(wl_display_dispatch_pending(display)<0)throw std::runtime_error("Wayland dispatch failed");}if(!running){wl_display_cancel_read(display);break;}const int flushed=wl_display_flush(display);if(flushed<0&&errno!=EAGAIN){wl_display_cancel_read(display);throw std::runtime_error("Wayland flush failed");}pollfd pfd{wl_display_get_fd(display),static_cast<short>(POLLIN|(flushed<0?POLLOUT:0)),0};const int n=poll(&pfd,1,console.busy()?50:smoke?100:-1);if(n>0&&(pfd.revents&POLLIN)){if(wl_display_read_events(display)<0)throw std::runtime_error("Wayland read failed");}else wl_display_cancel_read(display);if((n<0&&errno!=EINTR)||(pfd.revents&(POLLERR|POLLHUP|POLLNVAL)))throw std::runtime_error("Wayland connection lost");if(smoke&&std::chrono::steady_clock::now()>deadline)throw std::runtime_error("Wayland smoke timed out waiting for frame");}
        if(failed)throw std::runtime_error(failure.empty()?"Wayland callback failed":failure);std::cout<<"Wayland frames submitted="<<submitted<<" completed="<<completed<<'\n';return smoke&&completed==0?1:exit_code;
    }
};
}
int main(int argc,char** argv){
    bool smoke=false,fullscreen=false,native=false;
    for(int i=1;i<argc;++i){std::string a=argv[i];if(a=="--smoke")smoke=true;else if(a=="--fullscreen")fullscreen=true;else if(a=="--comos-seat")native=true;else if(a!="--desktop"){std::cerr<<"usage: sis-graph-wayland [--desktop] [--fullscreen] [--smoke] [--comos-seat]\n";return 2;}}
    if(native){
#ifndef SIS_GRAPH_NATIVE_SEAT
        std::cerr<<"COMOS seat contract disabled in host build\n";return 2;
#else
        if(smoke||getuid()!=1000||geteuid()!=1000){std::cerr<<"COMOS seat requires dedicated UID 1000 and interactive mode\n";return 2;}
#endif
    }
    try{Host h(smoke,fullscreen,native);return h.run();}catch(const std::exception& e){std::cerr<<"sis-graph-wayland: "<<e.what()<<'\n';return 1;}
}
