// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <QPlainTextEdit>
#include <QStringDecoder>
#include <QSocketNotifier>
#include <QTimer>
#include <QWidget>
#include <sys/types.h>

class QLabel;
class QLineEdit;
class QPushButton;

class PtyTerminalWidget final : public QWidget {
public:
    explicit PtyTerminalWidget(QWidget *parent = nullptr);
    ~PtyTerminalWidget() override;

    bool startShell(const QString &cwd);
    void stopShell();
    bool sendInput(const QString &line);
    bool sendBytes(const char *data, qsizetype len);
    QString outputText() const;
    bool isRunning() const;
    void focusTerminal();

protected:
    bool eventFilter(QObject *object, QEvent *event) override;

private:
    void updateWindowSize();
    QStringDecoder decoder{QStringDecoder::Utf8};
    int ansiState = 0;
    void onReadyRead();
    void checkChild();
    void appendSanitized(const QByteArray &bytes);
    void updateStatusLabel();

    int masterFd = -1;
    pid_t childPid = -1;
    QString currentCwd;
    QSocketNotifier *notifier = nullptr;
    QTimer *pollTimer = nullptr;
    QLabel *statusLabel = nullptr;
    QPlainTextEdit *display = nullptr;
    QLineEdit *inputLine = nullptr;
    QPushButton *sendBtn = nullptr;
    QPushButton *sigintBtn = nullptr;
    QPushButton *eofBtn = nullptr;
    QPushButton *restartBtn = nullptr;
};

