// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/vector.hpp"
#include "sis/graph/typography.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <locale>
#include <ostream>
#include <stdexcept>

namespace sis::graph {
namespace {
constexpr Color paper{239,241,232}, ink{28,49,43}, muted{80,107,94}, panel{248,249,242}, edge{163,185,173}, accent{190,217,199}, white{255,255,255}, dark{29,49,43};
constexpr std::size_t max_paths=32768, max_segments=262144;
Segment m(double x,double y){return {Verb::move,{x,y}};}
Segment l(double x,double y){return {Verb::line,{x,y}};}
Segment c(Vertex a,Vertex b,Vertex d){return {Verb::cubic,a,b,d};}
Segment z(){return {Verb::close};}
void dimension(int w,int h){if(w<1||h<1||w>max_dimension||h>max_dimension)throw std::invalid_argument("invalid surface dimensions");}
void coordinate(Vertex p){if(!std::isfinite(p.x)||!std::isfinite(p.y)||std::abs(p.x)>16384||std::abs(p.y)>16384)throw std::invalid_argument("invalid coordinate");}
// Original, deliberately small 5x7 uppercase geometric alphabet. Text shaping is a separate layer.
using Glyph=std::array<unsigned,7>;
Glyph glyph(char ch){
 if(ch>='a'&&ch<='z')ch=static_cast<char>(ch-'a'+'A');
 switch(ch){
 case 'A':return {14,17,17,31,17,17,17}; case 'B':return {30,17,17,30,17,17,30};
 case 'C':return {14,17,16,16,16,17,14}; case 'D':return {30,17,17,17,17,17,30};
 case 'E':return {31,16,16,30,16,16,31}; case 'F':return {31,16,16,30,16,16,16};
 case 'G':return {14,17,16,23,17,17,15}; case 'H':return {17,17,17,31,17,17,17};
 case 'I':return {14,4,4,4,4,4,14}; case 'J':return {7,2,2,2,18,18,12};
 case 'K':return {17,18,20,24,20,18,17}; case 'L':return {16,16,16,16,16,16,31};
 case 'M':return {17,27,21,21,17,17,17}; case 'N':return {17,25,21,19,17,17,17};
 case 'O':return {14,17,17,17,17,17,14}; case 'P':return {30,17,17,30,16,16,16};
 case 'Q':return {14,17,17,17,21,18,13}; case 'R':return {30,17,17,30,20,18,17};
 case 'S':return {15,16,16,14,1,1,30}; case 'T':return {31,4,4,4,4,4,4};
 case 'U':return {17,17,17,17,17,17,14}; case 'V':return {17,17,17,17,17,10,4};
 case 'W':return {17,17,17,21,21,21,10}; case 'X':return {17,17,10,4,10,17,17};
 case 'Y':return {17,17,10,4,4,4,4}; case 'Z':return {31,1,2,4,8,16,31};
 case '0':return {14,17,19,21,25,17,14}; case '1':return {4,12,4,4,4,4,14};
 case '2':return {14,17,1,2,4,8,31}; case '3':return {30,1,1,14,1,1,30};
 case '4':return {2,6,10,18,31,2,2}; case '5':return {31,16,16,30,1,1,30};
 case '6':return {14,16,16,30,17,17,14}; case '7':return {31,1,2,4,8,8,8};
 case '8':return {14,17,17,14,17,17,14}; case '9':return {14,17,17,15,1,1,14};
 case '/':return {1,1,2,4,8,16,16}; case '-':return {0,0,0,31,0,0,0};
 case '_':return {0,0,0,0,0,0,31}; case '.':return {0,0,0,0,0,12,12};
 case ':':return {0,12,12,0,12,12,0}; case '>':return {16,8,4,2,4,8,16};
 case ' ':return {}; default:return {14,17,1,2,4,0,4}; }
}
void append_rect(std::vector<Segment>& p,double x,double y,double w,double h){p.insert(p.end(),{m(x,y),l(x+w,y),l(x+w,y+h),l(x,y+h),z()});}
void box(Scene& s,Rect r,Color col){rectangle(s,r.x*cell_width,r.y*cell_height,r.w*cell_width,r.h*cell_height,col);}
void text_in(Scene& s,Rect r,std::string_view text,Color col){
 if(r.w<1||r.h<1)return;
 label_fit(s,r.x*cell_width+6,r.y*cell_height+2,2,text,col,std::max(0,r.w*cell_width-12));
}
void pane(Scene& s,Rect r,Focus f,const State& state,std::string_view title){
 box(s,r,edge);rectangle(s,r.x*cell_width+1,r.y*cell_height+1,r.w*cell_width-2,r.h*cell_height-2,panel);
 Rect top{r.x,r.y,r.w,1};box(s,top,state.focus==f?accent:paper);text_in(s,top,title,ink);
}
struct Edge{Vertex a,b;};
void add_edge(std::vector<Edge>& edges,Vertex a,Vertex b){if(a.y!=b.y)edges.push_back({a,b});}
Vertex bez(Vertex a,Vertex b,Vertex c1,Vertex d,double t){const double q=1-t;return {q*q*q*a.x+3*q*q*t*b.x+3*q*t*t*c1.x+t*t*t*d.x,q*q*q*a.y+3*q*q*t*b.y+3*q*t*t*c1.y+t*t*t*d.y};}
std::vector<Edge> edges_for(const Path& p){std::vector<Edge> e;Vertex cur{},start{};bool open=false;
 for(const auto& v:p.segments){switch(v.verb){case Verb::move:if(open)add_edge(e,cur,start);cur=start=v.a;open=true;break;case Verb::line:add_edge(e,cur,v.a);cur=v.a;break;case Verb::cubic:{const auto old=cur;for(int i=1;i<=32;++i){auto n=bez(old,v.a,v.b,v.c,i/32.0);add_edge(e,cur,n);cur=n;}break;}case Verb::close:if(open)add_edge(e,cur,start);cur=start;open=false;break;}}
 if(open)add_edge(e,cur,start);
 return e;
}
void blend(Color& dst,Color src){const unsigned a=src.a,inv=255-a;auto f=[&](unsigned x,unsigned y){return static_cast<std::uint8_t>((x*a+y*inv+127)/255);};dst={f(src.r,dst.r),f(src.g,dst.g),f(src.b,dst.b),255};}
void path_data(std::ostream& o,const Path& p,bool json){
 bool first=true;for(const auto& v:p.segments){if(json&&!first)o<<',';first=false;
 const char* cmd=v.verb==Verb::move?"M":v.verb==Verb::line?"L":v.verb==Verb::cubic?"C":"Z";
 if(json)o<<"[\""<<cmd<<'"';else o<<cmd;
 auto point=[&](Vertex a){o<<(json?',':' ')<<a.x<<(json?',':' ')<<a.y;};
 if(v.verb!=Verb::close)point(v.a);
 if(v.verb==Verb::cubic){point(v.b);point(v.c);}if(json)o<<']';else o<<' ';
 }
}
} // namespace
void validate(const Scene& s){dimension(s.width,s.height);if(s.paths.size()>max_paths)throw std::invalid_argument("path limit");std::size_t total=0;
 for(const auto& p:s.paths){if(p.segments.size()>max_segments-total)throw std::invalid_argument("segment limit");total+=p.segments.size();bool open=false;for(const auto& v:p.segments){switch(v.verb){case Verb::move:coordinate(v.a);open=true;break;case Verb::line:if(!open)throw std::invalid_argument("missing move");coordinate(v.a);break;case Verb::cubic:if(!open)throw std::invalid_argument("missing move");coordinate(v.a);coordinate(v.b);coordinate(v.c);break;case Verb::close:if(!open)throw std::invalid_argument("missing move");open=false;break;default:throw std::invalid_argument("invalid verb");}}}
}
void rectangle(Scene& s,double x,double y,double w,double h,Color col){if(w<=0||h<=0)return;Path p{col,{}};append_rect(p.segments,x,y,w,h);s.paths.push_back(std::move(p));}
void circle(Scene& s,double x,double y,double r,Color col){if(r<=0)return;const double k=r*0.5522847498307936;s.paths.push_back({col,{m(x+r,y),c({x+r,y+k},{x+k,y+r},{x,y+r}),c({x-k,y+r},{x-r,y+k},{x-r,y}),c({x-r,y-k},{x-k,y-r},{x,y-r}),c({x+k,y-r},{x+r,y-k},{x+r,y}),z()}});}
void label(Scene& s,double x,double y,double scale,std::string_view text,Color col){if(scale<=0||!std::isfinite(scale)||text.size()>256)throw std::invalid_argument("invalid label");Path p{col,{}};for(char ch:text){auto g=glyph(ch);for(std::size_t j=0;j<7;++j)for(unsigned i=0;i<5;++i)if(g[j]&(1U<<(4-i)))append_rect(p.segments,x+i*scale,y+static_cast<double>(j)*scale,scale,scale);x+=6*scale;}if(!p.segments.empty())s.paths.push_back(std::move(p));}
void label_fit(Scene& s,double x,double y,double scale,std::string_view text,Color col,double width){
 if(scale<=0||!std::isfinite(scale)||scale>28||!std::isfinite(width)||width<0||width>16384)throw std::invalid_argument("invalid fitted label");
 if(outline_typography_enabled()){(void)outline_label(s,x,y,scale==1?12:9*scale,text,col,width);return;}
 const auto n=static_cast<std::size_t>(std::min(256.0,std::floor(width/(6*scale))));label(s,x,y,scale,text.substr(0,n),col);
}
Size cells(int w,int h) noexcept{return {std::clamp(w/cell_width,1,4096),std::clamp(h/cell_height,1,4096)};}
Point pointer_cell(int x,int y) noexcept{return {x<0?-1:x/cell_width,y<0?-1:y/cell_height};}
Scene workspace(const State& state,int w,int h,std::string_view status){dimension(w,h);if(state.size!=cells(w,h)||!invariant(state))throw std::invalid_argument("viewport mismatch");Scene s{w,h,{}};rectangle(s,0,0,w,h,paper);const auto g=layout(state);
 if(g.menu_button.w==0){label(s,4,4,1,"RESIZE / ESC",ink);return s;}
 rectangle(s,0,0,w,cell_height,dark);box(s,g.menu_button,state.overlay==Overlay::menu?accent:muted);text_in(s,g.menu_button,"SYSTEM",state.overlay==Overlay::menu?ink:white);
 text_in(s,{12,0,state.size.w-12,1},"SIS-GRAPH / COMOS",white);
 pane(s,g.resources,Focus::resources,state,"RESOURCES");pane(s,g.research,Focus::research,state,"WORKSPACE");pane(s,g.terminal,Focus::terminal,state,"CONSOLE / REQUESTS");
 constexpr std::array<std::string_view,5> resources{"/LOCAL","/LOCAL/DISPLAY","/LOCAL/CPU","/DEV","/SIS"};
 for(std::size_t i=0;i<resources.size()&&static_cast<int>(i)+1<g.resources.h;++i)text_in(s,{g.resources.x,g.resources.y+1+static_cast<int>(i),g.resources.w,1},resources[i],muted);
 if(g.research.h>1)text_in(s,{g.research.x,g.research.y+1,g.research.w,1},"VECTOR DISPLAY LIST",ink);
 if(g.research.h>2)text_in(s,{g.research.x,g.research.y+2,g.research.w,1},"CPU / QT-FREE",muted);
 if(g.research.h>=7&&g.research.w>=16){const double x=g.research.x*cell_width+20,y=(g.research.y+3)*cell_height+5;rectangle(s,x,y,95,58,accent);circle(s,x+90,y+40,30,{31,108,92,160});}
 if(g.terminal.h>1)text_in(s,{g.terminal.x,g.terminal.y+1,g.terminal.w,1},status.empty()?"F1 MENU / TAB FOCUS":status,ink);
 if(state.overlay==Overlay::menu){box(s,g.overlay,dark);for(std::size_t i=0;i<operations.size();++i){const auto r=g.menu_items[i];box(s,r,state.menu_index==i?accent:dark);text_in(s,r,operation_label(operations[i]),state.menu_index==i?ink:white);}}
 if(state.overlay==Overlay::confirm){rectangle(s,0,0,w,h,{0,0,0,100});box(s,g.overlay,panel);text_in(s,{g.overlay.x,g.overlay.y,g.overlay.w,1},"Confirm operation?",ink);text_in(s,{g.overlay.x,g.overlay.y+1,g.overlay.w,1},operation_label(*state.pending),ink);box(s,g.yes,accent);box(s,g.no,edge);text_in(s,g.yes,"Yes",ink);text_in(s,g.no,"No",ink);}
 validate(s);return s;
}
Image rasterize(const Scene& s,unsigned samples){validate(s);if(samples!=1&&samples!=4)throw std::invalid_argument("samples must be 1 or 4");Image img{s.width,s.height,std::vector<Color>(static_cast<std::size_t>(s.width)*static_cast<std::size_t>(s.height),white)};
 const int n=static_cast<int>(samples), full=n*n;
 // Sample coverage of a path before blending once; no repeated alpha blending
 // on individual subpixels. Memory remains proportional to a single scanline.
 std::vector<int> partial(static_cast<std::size_t>(s.width)+1), delta(partial.size());
 for(const auto& p:s.paths){if(p.color.a==0)continue;const auto edges=edges_for(p);if(edges.empty())continue;double ymin=16384,ymax=-16384;for(auto e:edges){ymin=std::min({ymin,e.a.y,e.b.y});ymax=std::max({ymax,e.a.y,e.b.y});}const int lo=std::clamp(static_cast<int>(std::floor(ymin)),0,s.height),hi=std::clamp(static_cast<int>(std::ceil(ymax)),0,s.height);
 std::vector<double> xs;xs.reserve(edges.size());for(int y=lo;y<hi;++y){int left=s.width,right=0;std::fill(partial.begin(),partial.end(),0);std::fill(delta.begin(),delta.end(),0);
 for(int sub=0;sub<n;++sub){xs.clear();const double sy=y+(sub+.5)/n;for(auto e:edges){if((e.a.y<=sy&&sy<e.b.y)||(e.b.y<=sy&&sy<e.a.y))xs.push_back(e.a.x+(sy-e.a.y)*(e.b.x-e.a.x)/(e.b.y-e.a.y));}std::sort(xs.begin(),xs.end());
 for(std::size_t i=1;i<xs.size();i+=2){const int a=std::clamp(static_cast<int>(std::ceil(xs[i-1]*n-.5)),0,s.width*n),b=std::clamp(static_cast<int>(std::ceil(xs[i]*n-.5)),0,s.width*n);if(a>=b)continue;const int x0=a/n,x1=(b-1)/n;left=std::min(left,x0);right=std::max(right,x1+1);if(x0==x1){partial[static_cast<std::size_t>(x0)]+=b-a;continue;}partial[static_cast<std::size_t>(x0)]+=n-a%n;partial[static_cast<std::size_t>(x1)]+=b-x1*n;delta[static_cast<std::size_t>(x0+1)]+=n;delta[static_cast<std::size_t>(x1)]-=n;}}
 int run=0;for(int x=left;x<right;++x){const auto ix=static_cast<std::size_t>(x);run+=delta[ix];const int coverage=partial[ix]+run;if(coverage==0)continue;auto color=p.color;color.a=static_cast<std::uint8_t>((static_cast<int>(color.a)*coverage+full/2)/full);blend(img.pixels[static_cast<std::size_t>(y)*static_cast<std::size_t>(s.width)+ix],color);}}}
 return img;
}
void write_ppm(std::ostream& o,const Image& i){dimension(i.width,i.height);if(i.pixels.size()!=static_cast<std::size_t>(i.width)*static_cast<std::size_t>(i.height))throw std::invalid_argument("invalid image");o<<"P6\n"<<i.width<<' '<<i.height<<"\n255\n";for(auto p:i.pixels){const char bytes[]{static_cast<char>(p.r),static_cast<char>(p.g),static_cast<char>(p.b)};o.write(bytes,3);}if(!o)throw std::runtime_error("PPM write failed");}
void write_json(std::ostream& o,const Scene& s){validate(s);o.imbue(std::locale::classic());o<<std::setprecision(17)<<"{\"schema\":\"sis-graph.display-list.v1\",\"width\":"<<s.width<<",\"height\":"<<s.height<<",\"paths\":[";bool first=true;for(const auto& p:s.paths){if(!first)o<<',';first=false;o<<"{\"rgba\":["<<+p.color.r<<','<<+p.color.g<<','<<+p.color.b<<','<<+p.color.a<<"],\"segments\":[";path_data(o,p,true);o<<"]}";}o<<"]}\n";if(!o)throw std::runtime_error("JSON write failed");}
void write_svg(std::ostream& o,const Scene& s){validate(s);o.imbue(std::locale::classic());o<<std::setprecision(17)<<"<svg xmlns=\"http://www.w3.org/2000/svg\" width=\""<<s.width<<"\" height=\""<<s.height<<"\" viewBox=\"0 0 "<<s.width<<' '<<s.height<<"\">\n<rect width=\"100%\" height=\"100%\" fill=\"white\"/>\n";for(const auto& p:s.paths){o<<"<path fill=\"rgb("<<+p.color.r<<','<<+p.color.g<<','<<+p.color.b<<")\" fill-opacity=\""<<p.color.a/255.0<<"\" fill-rule=\"evenodd\" d=\"";path_data(o,p,false);o<<"\"/>\n";}o<<"</svg>\n";if(!o)throw std::runtime_error("SVG write failed");}
} // namespace sis::graph
