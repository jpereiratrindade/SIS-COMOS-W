// SPDX-License-Identifier: GPL-3.0-only
#include "sis/graph/core.hpp"
#include <algorithm>
#include <type_traits>

namespace sis::graph {
namespace {
constexpr Size bounded(Size s) noexcept {
    return {std::clamp(s.w, 1, 4096), std::clamp(s.h, 1, 4096)};
}
constexpr bool fits(Size s) noexcept { return s.w >= 24 && s.h >= 9; }
constexpr bool sensitive(Operation op) noexcept {
    return op == Operation::return_console || op == Operation::restart_workspace
        || op == Operation::reboot_system || op == Operation::power_off;
}
void close(State& s) noexcept {
    s.overlay = Overlay::none; s.pending.reset(); s.pressed.reset(); s.menu_index = 0;
}
void toggle(State& s) noexcept {
    if (s.overlay == Overlay::confirm) return;
    if (s.overlay == Overlay::menu) close(s);
    else if (fits(s.size)) { s.overlay = Overlay::menu; s.menu_index = 0; }
}
void choose(Transition& t, std::size_t index) noexcept {
    if (index >= operations.size()) return;
    const auto op = operations[index];
    close(t.state);
    if (sensitive(op)) { t.state.overlay = Overlay::confirm; t.state.pending = op; }
    else t.request = Request{op};
}
void confirm(Transition& t, bool yes) noexcept {
    if (t.state.overlay != Overlay::confirm || !t.state.pending) return;
    if (yes) t.request = Request{*t.state.pending};
    close(t.state);
}
void activate(Transition& t, Target target) noexcept {
    auto& s = t.state;
    if (s.overlay == Overlay::confirm) {
        if (target == Target::confirm_yes) confirm(t,true);
        else if (target == Target::confirm_no) confirm(t,false);
        return;
    }
    if (target == Target::toggle_menu) { toggle(s); return; }
    if (s.overlay == Overlay::menu) {
        switch(target) {
            case Target::menu_0: choose(t,0); return;
            case Target::menu_1: choose(t,1); return;
            case Target::menu_2: choose(t,2); return;
            case Target::menu_3: choose(t,3); return;
            case Target::menu_4: choose(t,4); return;
            case Target::menu_5: choose(t,5); return;
            default: close(s); return; // consume dismissal; no click-through
        }
    }
    switch(target) {
        case Target::resources: s.focus=Focus::resources; break;
        case Target::research: s.focus=Focus::research; break;
        case Target::terminal: s.focus=Focus::terminal; break;
        default: break;
    }
}
} // namespace

bool Rect::contains(Point p) const noexcept {
    // Use widened differences, including for arbitrary untrusted coordinates.
    const auto dx = static_cast<std::int64_t>(p.x) - x;
    const auto dy = static_cast<std::int64_t>(p.y) - y;
    return w > 0 && h > 0 && dx >= 0 && dy >= 0 && dx < w && dy < h;
}
State initial(Size size) noexcept { State s; s.size=bounded(size); return s; }
Layout layout(const State& s) noexcept {
    const auto [w,h] = bounded(s.size);
    Layout l{};
    if (!fits({w,h})) return l; // tiny output: console fallback, no hit targets
    const int left = w/3;
    const int lower = std::max(2,h/4);
    l.menu_button={0,0,12,1};
    l.resources={0,1,left,h-1};
    l.research={left,1,w-left,h-1-lower};
    l.terminal={left,h-lower,w-left,lower};
    if (s.overlay==Overlay::menu) {
        l.overlay={0,1,24,static_cast<int>(operations.size())};
        for(std::size_t i=0;i<l.menu_items.size();++i)
            l.menu_items[i]={0,1+static_cast<int>(i),24,1};
    } else if (s.overlay==Overlay::confirm) {
        l.overlay={(w-24)/2,(h-5)/2,24,5};
        l.yes={l.overlay.x+1,l.overlay.y+3,10,1};
        l.no={l.overlay.x+13,l.overlay.y+3,10,1};
    }
    return l;
}
Target hit(const State& s, Point p) noexcept {
    const auto l=layout(s);
    if(s.overlay==Overlay::confirm) {
        if(l.yes.contains(p)) return Target::confirm_yes;
        if(l.no.contains(p)) return Target::confirm_no;
        return Target::none;
    }
    if(l.menu_button.contains(p)) return Target::toggle_menu;
    if(s.overlay==Overlay::menu) {
        constexpr std::array targets{Target::menu_0,Target::menu_1,Target::menu_2,Target::menu_3,Target::menu_4,Target::menu_5};
        for(std::size_t i=0;i<targets.size();++i) if(l.menu_items[i].contains(p)) return targets[i];
        return Target::none;
    }
    if(l.resources.contains(p)) return Target::resources;
    if(l.research.contains(p)) return Target::research;
    if(l.terminal.contains(p)) return Target::terminal;
    return Target::none;
}
bool invariant(const State& s) noexcept {
    return s.size==bounded(s.size) && s.menu_index<operations.size()
        && ((s.overlay==Overlay::confirm)==s.pending.has_value())
        && (!s.pending || sensitive(*s.pending))
        && (s.overlay==Overlay::menu || s.menu_index==0)
        && (fits(s.size) || (s.overlay==Overlay::none && !s.pressed));
}
Transition reduce(const State& s, const Event& event) noexcept {
    Transition t{s,{}};
    auto& n=t.state;
    std::visit([&](const auto& e) {
        using T=std::decay_t<decltype(e)>;
        if constexpr(std::is_same_v<T,Resize>) { n.size=bounded(e.size); close(n); }
        else if constexpr(std::is_same_v<T,FocusLost>) close(n);
        else if constexpr(std::is_same_v<T,PointerDown>) {
            if(fits(n.size)) n.pressed=hit(n,e.p);
        } else if constexpr(std::is_same_v<T,PointerUp>) {
            const auto target=hit(n,e.p);
            const auto previous=n.pressed;
            n.pressed.reset();
            if(previous && *previous==target) activate(t,target);
        } else if constexpr(std::is_same_v<T,KeyEvent>) {
            n.pressed.reset(); // keyboard interrupts any unfinished pointer gesture
            switch(e.key) {
                case Key::menu: toggle(n); break;
                case Key::escape: close(n); break;
                case Key::yes: confirm(t,true); break;
                case Key::no: confirm(t,false); break;
                case Key::activate:
                    if(n.overlay==Overlay::menu) choose(t,n.menu_index);
                    break; // never implicitly confirm a lifecycle request
                case Key::next:
                case Key::previous:
                    if(n.overlay==Overlay::menu) {
                        const auto step=e.key==Key::next?std::size_t{1}:operations.size()-1;
                        n.menu_index=(n.menu_index+step)%operations.size();
                    } else if(n.overlay==Overlay::none) {
                        const auto step=e.key==Key::next?1U:2U;
                        n.focus=static_cast<Focus>((static_cast<unsigned>(n.focus)+step)%3U);
                    }
                    break;
            }
        }
    },event);
    return t;
}
std::string_view name(Operation op) noexcept {
    switch(op) { case Operation::inspect_system:return "inspect_system";
        case Operation::inspect_display:return "inspect_display";
        case Operation::return_console:return "return_console";
        case Operation::restart_workspace:return "restart_workspace";
        case Operation::reboot_system:return "reboot_system";
        case Operation::power_off:return "power_off"; }
    return "unknown";
}
std::string_view operation_label(Operation op) noexcept {
    switch(op) {
        case Operation::inspect_system:return "System information";
        case Operation::inspect_display:return "Display information";
        case Operation::return_console:return "Exit to console";
        case Operation::restart_workspace:return "Restart workspace";
        case Operation::reboot_system:return "Restart computer";
        case Operation::power_off:return "Power off computer";
    }
    return "Unknown operation";
}
std::string_view name(Focus f) noexcept {
    switch(f) { case Focus::resources:return "resources"; case Focus::research:return "research";
        case Focus::terminal:return "terminal"; }
    return "unknown";
}
std::string_view name(Overlay o) noexcept {
    switch(o) { case Overlay::none:return "none"; case Overlay::menu:return "menu";
        case Overlay::confirm:return "confirm"; }
    return "unknown";
}
} // namespace sis::graph
