// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "sis/graph/windows.hpp"
#include <string>
namespace sis::graph {
// Transport-neutral desktop controller. Coordinates are surface pixels.
enum class SessionKey { menu, escape, next, previous, activate, yes, no, resources, research, console, cycle };
class Session {
    Size size_; State state_; Desktop desktop_; bool capture_{};
    bool dirty_{true}; std::string status_; unsigned requests_{}; std::optional<Request> request_;
    void dispatch(const Event&);
public:
    explicit Session(Size size={960,528});
    void resize(Size); void key(SessionKey); void down(Point); void motion(Point); void up(Point); void cancel();
    [[nodiscard]] bool dirty() const noexcept {return dirty_;}
    [[nodiscard]] Scene scene(std::string_view console={}) const;
    void clean() noexcept {dirty_=false;}
    [[nodiscard]] const Desktop& desktop() const noexcept {return desktop_;}
    [[nodiscard]] const State& state() const noexcept {return state_;}
    [[nodiscard]] const std::string& status() const noexcept {return status_;}
    // Consume immediately after each input event; this is not an authorization queue.
    [[nodiscard]] std::optional<Request> take_request() noexcept {auto r=request_;request_.reset();return r;}
    void report(std::string text);
    void restart_workspace();
    [[nodiscard]] unsigned requests() const noexcept {return requests_;}
};
}
