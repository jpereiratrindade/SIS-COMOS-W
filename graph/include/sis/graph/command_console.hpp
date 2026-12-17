// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <algorithm>
#include <array>
#include <cerrno>
#include <csignal>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <string_view>
#include <vector>
#include <fcntl.h>
#include <sys/wait.h>
#include <unistd.h>

namespace sis::graph {
// User-authorized, noninteractive commands. No privilege elevation, PTY or VT.
class CommandConsole {
    std::filesystem::path cwd_;
    std::string input_, partial_;
    std::vector<std::string> lines_;
    pid_t child_{-1}; int fd_{-1};
    void line(std::string s) { if(lines_.size()>=256)lines_.erase(lines_.begin()); lines_.push_back(std::move(s)); }
    void close_pipe(){if(fd_>=0){::close(fd_);fd_=-1;}}
    void consume(const char* b, std::size_t n){for(std::size_t i=0;i<n;++i){unsigned char c=static_cast<unsigned char>(b[i]);if(c=='\n'){line(std::move(partial_));partial_.clear();}else if(c=='\t'){partial_+=' ';}else if(c>=32&&c<=126){partial_+=static_cast<char>(c);}else if(c!='\r'){partial_+='?';}if(partial_.size()>=240){line(std::move(partial_));partial_.clear();}}}
public:
    CommandConsole(){std::error_code ec;cwd_=std::filesystem::current_path(ec);if(ec)cwd_="/";line("Command console / noninteractive shell");line("Enter: run | Ctrl+C: interrupt | F2/F3/F4: windows");}
    CommandConsole(const CommandConsole&)=delete; CommandConsole& operator=(const CommandConsole&)=delete;
    ~CommandConsole(){if(child_>0){::kill(-child_,SIGKILL);::kill(child_,SIGKILL);int s;while(::waitpid(child_,&s,0)<0&&errno==EINTR){}}close_pipe();}
    bool busy() const noexcept{return child_>0;}
    void type(std::string_view s){if(busy())return;for(unsigned char c:s)if(c>=32&&c<=126&&input_.size()<1024)input_+=static_cast<char>(c);}
    void backspace(){if(!busy()&&!input_.empty())input_.pop_back();}
    void interrupt(){if(busy()){::kill(-child_,SIGINT);::kill(child_,SIGINT);}else input_.clear();}
    std::string view() const {std::string s;for(const auto& l:lines_){s+=l;s+='\n';}if(!partial_.empty()){s+=partial_;s+='\n';}s+=busy()?"[running - Ctrl+C]":cwd_.string()+" $ "+input_+"_";return s;}
    void submit(){if(busy()||input_.empty())return;auto cmd=std::move(input_);input_.clear();line(cwd_.string()+" $ "+cmd);
        if(cmd=="cd"||cmd.starts_with("cd ")){auto path=cmd=="cd"?std::string(std::getenv("HOME")?std::getenv("HOME"):"/"):cmd.substr(3);std::error_code ec;auto next=std::filesystem::canonical(cwd_/path,ec);if(ec||!std::filesystem::is_directory(next,ec)||ec||::access(next.c_str(),X_OK)!=0)line("cd: unavailable directory");else cwd_=std::move(next);return;}
        int p[2];if(::pipe(p)<0){line("pipe failed");return;}int flags=::fcntl(p[0],F_GETFL);if(flags<0||::fcntl(p[0],F_SETFL,flags|O_NONBLOCK)<0){::close(p[0]);::close(p[1]);line("pipe setup failed");return;}
        auto pid=::fork();if(pid==0){::setpgid(0,0);::close(p[0]);int nullfd=::open("/dev/null",O_RDONLY);if(nullfd<0||::dup2(nullfd,0)<0||::dup2(p[1],1)<0||::dup2(p[1],2)<0)_exit(126);if(nullfd>2)::close(nullfd);if(p[1]>2)::close(p[1]);if(::chdir(cwd_.c_str())<0)_exit(126);::execl("/bin/sh","sh","-c",cmd.c_str(),static_cast<char*>(nullptr));_exit(127);}
        ::close(p[1]);if(pid<0){::close(p[0]);line("fork failed");return;}::setpgid(pid,pid);child_=pid;fd_=p[0];
    }
    bool pump(){if(!busy())return false;bool changed=false;auto drain=[&]{if(fd_<0)return;std::array<char,4096> b{};for(int i=0;i<16;++i){auto n=::read(fd_,b.data(),b.size());if(n>0){consume(b.data(),static_cast<std::size_t>(n));changed=true;}else if(n==0){close_pipe();break;}else if(errno==EINTR)continue;else{if(errno!=EAGAIN&&errno!=EWOULDBLOCK)close_pipe();break;}}};drain();int status=0;auto r=::waitpid(child_,&status,WNOHANG);if(r==child_||(r<0&&errno==ECHILD)){drain();close_pipe();child_=-1;if(!partial_.empty()){line(std::move(partial_));partial_.clear();}line(r<0?"[child unavailable]":WIFEXITED(status)?"[exit "+std::to_string(WEXITSTATUS(status))+"]":"[interrupted]");changed=true;}return changed;}
};
}
