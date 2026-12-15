// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/typography.hpp"
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <memory>
#include <iterator>
#include <stdexcept>
#include <unordered_map>
#ifdef SIS_GRAPH_HARFBUZZ
#include <hb.h>
#include <hb-ot.h>
#endif
namespace sis::graph {
#ifdef SIS_GRAPH_HARFBUZZ
namespace {
// Reject malformed UTF-8 and control characters before shaping.
void check_text(std::string_view text) {
    for (std::size_t i=0;i<text.size();) {
        const unsigned a=static_cast<unsigned char>(text[i++]);
        unsigned cp=a,n=0,min=0;
        if(a>=0xc2&&a<=0xdf){cp=a&31U;n=1;min=0x80;}
        else if(a>=0xe0&&a<=0xef){cp=a&15U;n=2;min=0x800;}
        else if(a>=0xf0&&a<=0xf4){cp=a&7U;n=3;min=0x10000;}
        else if(a>=0x80)throw std::invalid_argument("invalid UTF-8");
        for(unsigned k=0;k<n;++k){if(i==text.size())throw std::invalid_argument("truncated UTF-8");const unsigned b=static_cast<unsigned char>(text[i++]);if((b&0xc0)!=0x80)throw std::invalid_argument("invalid UTF-8 continuation");cp=(cp<<6)|(b&63U);}
        if(cp<min||cp>0x10ffff||(cp>=0xd800&&cp<=0xdfff)||cp<32||(cp>=127&&cp<=159))throw std::invalid_argument("invalid text scalar");
    }
}
template<class T,void(*Destroy)(T*)> using Handle=std::unique_ptr<T,decltype(Destroy)>;
struct Outline {std::vector<Segment> segments;std::exception_ptr error;};
void push(void* data,Segment segment) noexcept {
    auto& o=*static_cast<Outline*>(data);if(o.error)return;
    try{if(o.segments.size()>=4096)throw std::runtime_error("glyph complexity limit");o.segments.push_back(segment);}catch(...){o.error=std::current_exception();}
}
void move(hb_draw_funcs_t*,void* d,hb_draw_state_t*,float x,float y,void*){push(d,{Verb::move,{x,y}});}
void line(hb_draw_funcs_t*,void* d,hb_draw_state_t*,float x,float y,void*){push(d,{Verb::line,{x,y}});}
void cubic(hb_draw_funcs_t*,void* d,hb_draw_state_t*,float x1,float y1,float x2,float y2,float x3,float y3,void*){push(d,{Verb::cubic,{x1,y1},{x2,y2},{x3,y3}});}
void close(hb_draw_funcs_t*,void* d,hb_draw_state_t*,void*){push(d,{Verb::close});}
std::string font_file(){
    if(const char* p=std::getenv("SIS_GRAPH_FONT");p&&*p)return p;
    for(const char* p:{"/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf","/usr/share/fonts/dejavu/DejaVuSans.ttf","/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"})if(std::filesystem::is_regular_file(p))return p;
    throw std::runtime_error("No DejaVu Sans; set SIS_GRAPH_FONT to a local outline font");
}
class Font {
    Handle<hb_blob_t,hb_blob_destroy> blob{nullptr,hb_blob_destroy};
    Handle<hb_face_t,hb_face_destroy> face{nullptr,hb_face_destroy};
    Handle<hb_font_t,hb_font_destroy> font{nullptr,hb_font_destroy};
    Handle<hb_draw_funcs_t,hb_draw_funcs_destroy> draw{nullptr,hb_draw_funcs_destroy};
    std::unordered_map<hb_codepoint_t,std::vector<Segment>> cache;
public:
    unsigned upem{};
    Font(){const auto p=font_file();if(std::filesystem::file_size(p)>32U*1024U*1024U)throw std::runtime_error("font exceeds size limit");blob.reset(hb_blob_create_from_file_or_fail(p.c_str()));if(!blob)throw std::runtime_error("font open failed");face.reset(hb_face_create(blob.get(),0));upem=hb_face_get_upem(face.get());if(!hb_face_get_glyph_count(face.get())||!upem||upem>65536)throw std::runtime_error("invalid font");font.reset(hb_font_create(face.get()));hb_ot_font_set_funcs(font.get());hb_font_set_scale(font.get(),static_cast<int>(upem),static_cast<int>(upem));draw.reset(hb_draw_funcs_create());hb_draw_funcs_set_move_to_func(draw.get(),move,nullptr,nullptr);hb_draw_funcs_set_line_to_func(draw.get(),line,nullptr,nullptr);hb_draw_funcs_set_cubic_to_func(draw.get(),cubic,nullptr,nullptr);hb_draw_funcs_set_close_path_func(draw.get(),close,nullptr,nullptr);hb_draw_funcs_make_immutable(draw.get());}
    hb_font_t* get() const {return font.get();}
    const std::vector<Segment>& glyph(hb_codepoint_t id){if(const auto it=cache.find(id);it!=cache.end())return it->second;if(cache.size()>=512)cache.clear();Outline outline;hb_font_draw_glyph(font.get(),id,draw.get(),&outline);if(outline.error)std::rethrow_exception(outline.error);return cache.emplace(id,std::move(outline.segments)).first->second;}
};
}
bool outline_typography_enabled() noexcept{return true;}
double outline_label(Scene& scene,double x,double y,double em,std::string_view text,Color color,double width){
    if(!std::isfinite(x)||!std::isfinite(y)||!std::isfinite(em)||!std::isfinite(width)||em<=0||em>256||width<0||width>16384||text.size()>256)throw std::invalid_argument("invalid outline label");
    check_text(text);if(text.empty()||width==0)return 0;
    thread_local Font font;const double scale=em/font.upem;
    Handle<hb_buffer_t,hb_buffer_destroy> buffer{hb_buffer_create(),hb_buffer_destroy};
    hb_buffer_add_utf8(buffer.get(),text.data(),static_cast<int>(text.size()),0,static_cast<int>(text.size()));hb_buffer_guess_segment_properties(buffer.get());hb_shape(font.get(),buffer.get(),nullptr,0);
    unsigned count=0;const auto* infos=hb_buffer_get_glyph_infos(buffer.get(),&count);const auto* positions=hb_buffer_get_glyph_positions(buffer.get(),nullptr);if(!hb_buffer_allocation_successful(buffer.get())||count>1024)throw std::runtime_error("shaping failed or glyph limit");
    double pen=0;std::vector<Path> result;std::size_t total=0;
    for(unsigned i=0;i<count;){unsigned end=i+1;while(end<count&&infos[end].cluster==infos[i].cluster)++end;double next=pen;std::vector<Path> group;double minx=x,maxx=x;
        for(unsigned k=i;k<end;++k){const auto& pos=positions[k];const double gx=x+next+pos.x_offset*scale,gy=y+em*.85-pos.y_offset*scale;Path path{color,font.glyph(infos[k].codepoint)};
            auto convert=[&](Vertex& v){v={gx+v.x*scale,gy-v.y*scale};minx=std::min(minx,v.x);maxx=std::max(maxx,v.x);};
            for(auto& seg:path.segments){if(seg.verb!=Verb::close)convert(seg.a);if(seg.verb==Verb::cubic){convert(seg.b);convert(seg.c);}}
            next+=pos.x_advance*scale;if(!path.segments.empty())group.push_back(std::move(path));}
        const double shift=x-minx;
        if(maxx+shift>x+width||next+shift>width||next<0)break;
        if(shift>0){for(auto& p:group)for(auto& seg:p.segments){if(seg.verb!=Verb::close)seg.a.x+=shift;if(seg.verb==Verb::cubic){seg.b.x+=shift;seg.c.x+=shift;}}next+=shift;}
        for(auto& p:group){total+=p.segments.size();if(total>32768)throw std::runtime_error("label path limit");result.push_back(std::move(p));}pen=next;i=end;
    }
    scene.paths.insert(scene.paths.end(),std::make_move_iterator(result.begin()),std::make_move_iterator(result.end()));return pen;
}
#else
bool outline_typography_enabled() noexcept{return false;}
double outline_label(Scene&,double,double,double,std::string_view,Color,double){throw std::runtime_error("outline typography disabled at build time");}
#endif
}
