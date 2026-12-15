// SPDX-License-Identifier: GPL-3.0-only
#define _XOPEN_SOURCE 600
#include "pty_terminal.h"

#include <QHBoxLayout>
#include <QKeyEvent>
#include <QFontDatabase>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QVBoxLayout>

#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <signal.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <termios.h>
#include <unistd.h>

namespace {
QString stripAnsi(const QByteArray &raw) {
    QByteArray out;
    out.reserve(raw.size());
    for (int i = 0; i < raw.size(); ++i) {
        const unsigned char c = static_cast<unsigned char>(raw.at(i));
        if (c == 0x1b) {
            if (i + 1 < raw.size() && raw.at(i + 1) == '[') {
                i += 2;
                while (i < raw.size()) {
                    const unsigned char ch = static_cast<unsigned char>(raw.at(i));
                    if (ch >= 0x40 && ch <= 0x7e) break;
                    ++i;
                }
                continue;
            }
            continue;
        }
        if (c == '\r') continue;
        if (c == '\n' || c == '\t' || (c >= 0x20 && c < 0x7f) || c >= 0x80) {
            out.append(static_cast<char>(c));
        }
    }
    return QString::fromUtf8(out);
}
} // namespace

PtyTerminalWidget::PtyTerminalWidget(QWidget *parent) : QWidget(parent) {
    auto *root = new QVBoxLayout(this);
    root->setContentsMargins(0, 0, 0, 0);

    auto *top = new QHBoxLayout;
    statusLabel = new QLabel("PTY: stopped");
    statusLabel->setTextFormat(Qt::PlainText);
    top->addWidget(statusLabel, 1);

    sigintBtn = new QPushButton("Ctrl+C");
    eofBtn = new QPushButton("Ctrl+D");
    restartBtn = new QPushButton("Restart Shell");
    top->addWidget(sigintBtn);
    top->addWidget(eofBtn);
    top->addWidget(restartBtn);
    root->addLayout(top);

    display = new QPlainTextEdit;
    display->setReadOnly(true);
    display->setFocusPolicy(Qt::StrongFocus);
    display->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));
    display->installEventFilter(this);
    display->setMaximumBlockCount(4000);
    display->setStyleSheet("background:#162b2b;color:#f5f3e6");
    root->addWidget(display, 1);

    auto *bottom = new QHBoxLayout;
    inputLine = new QLineEdit;
    inputLine->setPlaceholderText("PTY command line (Enter sends directly to shell)...");
    sendBtn = new QPushButton("Send");
    bottom->addWidget(inputLine, 1);
    bottom->addWidget(sendBtn);
    root->addLayout(bottom);

    pollTimer = new QTimer(this);
    pollTimer->setInterval(200);
    connect(pollTimer, &QTimer::timeout, this, [this] { checkChild(); });

    auto submit = [this] {
        const QString text = inputLine->text();
        inputLine->clear();
        sendInput(text);
    };
    connect(inputLine, &QLineEdit::returnPressed, this, submit);
    connect(sendBtn, &QPushButton::clicked, this, submit);
    connect(sigintBtn, &QPushButton::clicked, this, [this] {
        const char ch = 0x03;
        sendBytes(&ch, 1);
    });
    connect(eofBtn, &QPushButton::clicked, this, [this] {
        const char ch = 0x04;
        sendBytes(&ch, 1);
    });
    connect(restartBtn, &QPushButton::clicked, this, [this] {
        if (!currentCwd.isEmpty()) startShell(currentCwd);
    });
}

PtyTerminalWidget::~PtyTerminalWidget() {
    stopShell();
}

void PtyTerminalWidget::focusTerminal() { display->setFocus(); }

void PtyTerminalWidget::updateWindowSize() {
    if (masterFd < 0) return;
    struct winsize ws {};
    ws.ws_col = static_cast<unsigned short>(qBound(1, display->viewport()->width() / qMax(1, display->fontMetrics().horizontalAdvance('M')), 1000));
    ws.ws_row = static_cast<unsigned short>(qBound(1, display->viewport()->height() / qMax(1, display->fontMetrics().height()), 1000));
    ioctl(masterFd, TIOCSWINSZ, &ws);
}

bool PtyTerminalWidget::eventFilter(QObject *object, QEvent *event) {
    if (object != display) return QWidget::eventFilter(object, event);
    if (event->type() == QEvent::Resize) {
        updateWindowSize();
        return false;
    }
    if (event->type() == QEvent::ShortcutOverride) {
        event->accept();
        return true;
    }
    if (event->type() != QEvent::KeyPress) return QWidget::eventFilter(object, event);
    auto *key = static_cast<QKeyEvent *>(event);
    const auto mods = key->modifiers();
    if ((mods & Qt::ControlModifier) && (mods & Qt::ShiftModifier) && key->key() == Qt::Key_C) {
        display->copy();
        return true;
    }
    QByteArray data;
    switch (key->key()) {
    case Qt::Key_Return: case Qt::Key_Enter: data = "\r"; break;
    case Qt::Key_Backspace: data = QByteArray(1, char(127)); break;
    case Qt::Key_Tab: data = "\t"; break;
    case Qt::Key_Up: data = "\x1b[A"; break;
    case Qt::Key_Down: data = "\x1b[B"; break;
    case Qt::Key_Right: data = "\x1b[C"; break;
    case Qt::Key_Left: data = "\x1b[D"; break;
    case Qt::Key_Home: data = "\x1b[H"; break;
    case Qt::Key_End: data = "\x1b[F"; break;
    case Qt::Key_Delete: data = "\x1b[3~"; break;
    case Qt::Key_Escape: data = "\x1b"; break;
    default:
        if ((mods & Qt::ControlModifier) && !(mods & Qt::AltModifier) && key->key() >= Qt::Key_A && key->key() <= Qt::Key_Z)
            data = QByteArray(1, char(key->key() - Qt::Key_A + 1));
        else data = key->text().toUtf8();
    }
    if (data.isEmpty()) return QWidget::eventFilter(object, event);
    if (!sendBytes(data.constData(), data.size())) statusLabel->setText("PTY input unavailable; restart shell if needed");
    return true;
}

void PtyTerminalWidget::updateStatusLabel() {
    if (isRunning()) {
        statusLabel->setText(QString("PTY: running (pid %1) cwd=%2").arg(childPid).arg(currentCwd));
    } else {
        statusLabel->setText(QString("PTY: stopped cwd=%1").arg(currentCwd));
    }
}

bool PtyTerminalWidget::isRunning() const {
    return masterFd >= 0 && childPid > 0;
}

bool PtyTerminalWidget::startShell(const QString &cwd) {
    stopShell();
    currentCwd = cwd;

    if (geteuid() == 0) {
        display->appendPlainText("[COMOS-W] Refusing interactive PTY shell as root (UID 0).\n");
        updateStatusLabel();
        return false;
    }

    int mfd = posix_openpt(O_RDWR | O_NOCTTY);
    if (mfd < 0) {
        display->appendPlainText(QString("[COMOS-W] posix_openpt failed: %1\n").arg(std::strerror(errno)));
        updateStatusLabel();
        return false;
    }
    if (fcntl(mfd, F_SETFD, FD_CLOEXEC) != 0 || grantpt(mfd) != 0 || unlockpt(mfd) != 0) {
        display->appendPlainText("[COMOS-W] PTY setup (grantpt/unlockpt) failed.\n");
        ::close(mfd);
        updateStatusLabel();
        return false;
    }

    char slaveName[128] = {};
    if (ptsname_r(mfd, slaveName, sizeof(slaveName)) != 0) {
        display->appendPlainText("[COMOS-W] ptsname_r failed.\n");
        ::close(mfd);
        updateStatusLabel();
        return false;
    }

    const QByteArray cwdBytes = cwd.toUtf8();
    const pid_t pid = fork();
    if (pid < 0) {
        display->appendPlainText("[COMOS-W] fork failed.\n");
        ::close(mfd);
        updateStatusLabel();
        return false;
    }

    if (pid == 0) {
        ::close(mfd);
        setsid();
        const int sfd = ::open(slaveName, O_RDWR);
        if (sfd < 0) _exit(126);
        ioctl(sfd, TIOCSCTTY, 0);

        struct winsize ws {};
        ws.ws_row = 32;
        ws.ws_col = 100;
        ioctl(sfd, TIOCSWINSZ, &ws);

        dup2(sfd, STDIN_FILENO);
        dup2(sfd, STDOUT_FILENO);
        dup2(sfd, STDERR_FILENO);
        if (sfd > STDERR_FILENO) ::close(sfd);

        long maxFd = sysconf(_SC_OPEN_MAX);
        if (maxFd < 0 || maxFd > 4096) maxFd = 4096;
        for (int fd = 3; fd < static_cast<int>(maxFd); ++fd) {
            ::close(fd);
        }

        setenv("TERM", "dumb", 1);
        setenv("PS1", "comos-dev$ ", 1);
        if (!cwdBytes.isEmpty()) {
            if (chdir(cwdBytes.constData()) != 0) _exit(125);
        }
        execl("/bin/sh", "sh", "-i", static_cast<char *>(nullptr));
        _exit(127);
    }

    const int flags = fcntl(mfd, F_GETFL, 0);
    if (flags >= 0) fcntl(mfd, F_SETFL, flags | O_NONBLOCK);

    masterFd = mfd;
    childPid = pid;
    decoder.resetState();
    ansiState = 0;
    updateWindowSize();
    notifier = new QSocketNotifier(masterFd, QSocketNotifier::Read, this);
    connect(notifier, &QSocketNotifier::activated, this, [this] { onReadyRead(); });
    pollTimer->start();
    updateStatusLabel();
    return true;
}

void PtyTerminalWidget::stopShell() {
    pollTimer->stop();
    if (notifier) {
        notifier->setEnabled(false);
        delete notifier;
        notifier = nullptr;
    }
    if (masterFd >= 0) {
        ::close(masterFd);
        masterFd = -1;
    }
    if (childPid > 0) {
        ::kill(-childPid, SIGHUP);
        int status = 0;
        for (int i = 0; i < 10; ++i) {
            if (waitpid(childPid, &status, WNOHANG) == childPid) {
                childPid = -1;
                break;
            }
            usleep(20000);
        }
        if (childPid > 0) {
            ::kill(-childPid, SIGKILL);
            waitpid(childPid, &status, 0);
            childPid = -1;
        }
    }
    updateStatusLabel();
}

bool PtyTerminalWidget::sendBytes(const char *data, qsizetype len) {
    if (masterFd < 0 || len <= 0) return false;
    qsizetype written = 0;
    while (written < len) {
        const ssize_t n = ::write(masterFd, data + written, static_cast<size_t>(len - written));
        if (n > 0) {
            written += n;
        } else if (errno == EINTR) {
            continue;
        } else {
            return false;
        }
    }
    return true;
}

bool PtyTerminalWidget::sendInput(const QString &line) {
    const QByteArray bytes = line.toUtf8() + '\n';
    return sendBytes(bytes.constData(), bytes.size());
}

void PtyTerminalWidget::onReadyRead() {
    if (masterFd < 0) return;
    char buf[4096];
    // Limit per-event work so continuous output cannot starve mouse/keyboard events.
    for (int batch = 0; batch < 8; ++batch) {
        const ssize_t n = ::read(masterFd, buf, sizeof(buf));
        if (n > 0) {
            appendSanitized(QByteArray(buf, static_cast<int>(n)));
        } else {
            if (n == 0 || (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) {
                checkChild();
            }
            break;
        }
    }
}

void PtyTerminalWidget::checkChild() {
    if (childPid <= 0) return;
    int status = 0;
    const pid_t r = waitpid(childPid, &status, WNOHANG);
    if (r == childPid) {
        childPid = -1;
        if (notifier) {
            notifier->setEnabled(false);
            delete notifier;
            notifier = nullptr;
        }
        if (masterFd >= 0) {
            ::close(masterFd);
            masterFd = -1;
        }
        pollTimer->stop();
        if (WIFEXITED(status)) {
            display->appendPlainText(QString("\n[PTY exited with code %1]\n").arg(WEXITSTATUS(status)));
        } else if (WIFSIGNALED(status)) {
            display->appendPlainText(QString("\n[PTY terminated by signal %1]\n").arg(WTERMSIG(status)));
        }
        updateStatusLabel();
    }
}

void PtyTerminalWidget::appendSanitized(const QByteArray &bytes) {
    QByteArray plain;
    for (unsigned char c : bytes) {
        // Transcript mode: consume CSI/OSC across reads, do not pretend to emulate a VT.
        if (ansiState == 1) { ansiState = c == '[' ? 2 : c == ']' ? 3 : 0; continue; }
        if (ansiState == 2) { if (c >= 0x40 && c <= 0x7e) ansiState = 0; continue; }
        if (ansiState == 3) { if (c == 7) ansiState = 0; else if (c == 27) ansiState = 4; continue; }
        if (ansiState == 4) { ansiState = c == '\\' ? 0 : 3; continue; }
        if (c == 27) { ansiState = 1; continue; }
        if (c == '\n' || c == '\t' || (c >= 0x20 && c != 0x7f)) plain.append(char(c));
    }
    const QString clean = decoder(plain);
    if (clean.isEmpty()) return;
    auto cursor = display->textCursor();
    cursor.movePosition(QTextCursor::End);
    cursor.insertText(clean);
    display->setTextCursor(cursor);
    display->ensureCursorVisible();
}

QString PtyTerminalWidget::outputText() const {
    return display->toPlainText();
}

