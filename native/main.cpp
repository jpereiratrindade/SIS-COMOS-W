// SPDX-License-Identifier: GPL-3.0-only
// Native text-centric development workstation seat.
// Separates observation, text editing, explicit user authorization, and execution.
#include "pty_terminal.h"

#include <QApplication>
#include <QCloseEvent>
#include <QCoreApplication>
#include <QDebug>
#include <QElapsedTimer>
#include <QFileDialog>
#include <QFontDatabase>
#include <QHBoxLayout>
#include <QInputDialog>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QKeySequence>
#include <QLabel>
#include <QLineEdit>
#include <QListWidget>
#include <QMessageBox>
#include <QMenuBar>
#include <QMenu>
#include <QPlainTextEdit>
#include <QProcess>
#include <QPushButton>
#include <QShortcut>
#include <QSplitter>
#include <QTabWidget>
#include <QTextCursor>
#include <QTimer>
#include <QVBoxLayout>
#include <QWidget>
#include <stdexcept>

namespace {
constexpr qint64 limit = 1024 * 1024;

class Backend {
    QProcess child;
public:
    Backend() {
        child.setProcessChannelMode(QProcess::SeparateChannels);
        child.setStandardErrorFile(QProcess::nullDevice());
        const QString bridge = qEnvironmentVariable("COMOS_W_BRIDGE", "/usr/lib/comos-w/native_bridge.py");
        const QString python = qEnvironmentVariable("COMOS_W_PYTHON", "/usr/bin/python3");
        child.start(python, {QStringLiteral("-B"), bridge});
        if (!child.waitForStarted(5000)) throw std::runtime_error("Backend did not start");
    }
    ~Backend() {
        child.closeWriteChannel();
        if (!child.waitForFinished(1000)) {
            child.kill();
            child.waitForFinished(1000);
        }
    }
    QJsonValue call(QJsonObject request) {
        auto line = QJsonDocument(request).toJson(QJsonDocument::Compact) + '\n';
        if (line.size() > limit || child.state() != QProcess::Running)
            throw std::runtime_error("Backend unavailable or request exceeds limit");
        if (child.write(line) != line.size()) throw std::runtime_error("Backend write failed");
        QElapsedTimer timer;
        timer.start();
        while (!child.canReadLine()) {
            const int remaining = 5000 - int(timer.elapsed());
            if (remaining <= 0 || child.bytesAvailable() > limit || !child.waitForReadyRead(remaining)) {
                child.kill();
                child.waitForFinished(1000);
                throw std::runtime_error("Backend timeout or framing error; restart the seat");
            }
        }
        const QByteArray reply = child.readLine(limit + 1);
        QJsonParseError err;
        const auto parsed = QJsonDocument::fromJson(reply, &err);
        if (reply.size() > limit || !reply.endsWith('\n') || err.error != QJsonParseError::NoError || !parsed.isObject()) {
            child.kill();
            child.waitForFinished(1000);
            throw std::runtime_error("Invalid backend response; restart the seat");
        }
        const auto obj = parsed.object();
        if (obj.value("ok") != QJsonValue(true))
            throw std::runtime_error(obj.value("error").toString("Backend refused request").toStdString());
        return obj.value("result");
    }
};

class Seat final : public QWidget {
    Backend backend;

    // Top bar & status
    QLabel *topBar = nullptr;
    QLabel *status = nullptr;

    // Left tabs: Namespace & Files
    QTabWidget *leftTabs = nullptr;
    QListWidget *resources = nullptr;
    QLabel *fsPathLabel = nullptr;
    QListWidget *filesList = nullptr;

    // Right top tabs: Editor, Inspector, Research, Hypotheses
    QTabWidget *topTabs = nullptr;
    QLabel *editorPathLabel = nullptr;
    QPlainTextEdit *editor = nullptr;
    QLabel *heading = nullptr;
    QPlainTextEdit *output = nullptr;
    QPlainTextEdit *research = nullptr;
    QPlainTextEdit *hypotheses = nullptr;
    QPlainTextEdit *selection = nullptr;

    // Right bottom tabs: PTY Terminal & Explicit Command Runner
    QTabWidget *bottomTabs = nullptr;
    PtyTerminalWidget *pty = nullptr;
    QLabel *runCwdLabel = nullptr;
    QLineEdit *cmdInput = nullptr;
    QListWidget *runsList = nullptr;
    QPlainTextEdit *runOutput = nullptr;
    QTimer *runPollTimer = nullptr;

    // State
    QString devRoot;
    QString currentDirRel;
    QString activeProject;
    QString openFileRel;
    QString openFileSha;
    bool fileDirty = false;

    QString activeRunId;
    QStringList recentCommands;
    QJsonObject savedNotes;
    bool notesLoaded = false;
    bool smoke = false;

    QJsonObject notes() const {
        return {{"research", research->toPlainText()}, {"hypotheses", hypotheses->toPlainText()}};
    }

    void updateHeader() {
        const QString proj = activeProject.isEmpty() ? QStringLiteral("(none)") : activeProject;
        const QString file = openFileRel.isEmpty() ? QStringLiteral("(none)") : (openFileRel + (fileDirty ? "*" : ""));
        topBar->setText(QString("COMOS-W  /  Native Dev Environment  |  Project: %1  |  File: %2").arg(proj, file));
        runCwdLabel->setText(QString("CWD: %1").arg(currentDirRel.isEmpty() ? QStringLiteral(".") : currentDirRel));
    }

    void error(const std::exception &e) {
        status->setText(QStringLiteral("Refused: ") + QString::fromUtf8(e.what()));
    }

    void refreshNamespace() {
        const auto rows = backend.call({{"op", "list"}}).toArray();
        resources->clear();
        for (const auto &row : rows) {
            const auto obj = row.toObject();
            auto *item = new QListWidgetItem(obj.value("label").toString(), resources);
            item->setData(Qt::UserRole, obj.value("path").toString());
        }
    }

    void refreshFiles(const QString &relDir) {
        try {
            const auto res = backend.call({{"op", "fs_list"}, {"rel_path", relDir}}).toObject();
            currentDirRel = res.value("rel_path").toString();
            fsPathLabel->setText(QString("Dir: %1").arg(currentDirRel.isEmpty() ? QStringLiteral("/") : currentDirRel));
            filesList->clear();
            const auto entries = res.value("entries").toArray();
            for (const auto &entryVal : entries) {
                const auto entry = entryVal.toObject();
                const QString kind = entry.value("kind").toString();
                const QString name = entry.value("name").toString();
                const QString label = (kind == "dir") ? (QStringLiteral("[DIR] ") + name) : name;
                auto *item = new QListWidgetItem(label, filesList);
                item->setData(Qt::UserRole, entry.value("rel_path").toString());
                item->setData(Qt::UserRole + 1, kind);
            }
            if (currentDirRel.startsWith("projects/")) {
                const QString rest = currentDirRel.mid(9);
                activeProject = rest.section('/', 0, 0);
            }
            updateHeader();
        } catch (const std::exception &e) {
            error(e);
        }
    }

    bool inspect(QString path) {
        try {
            auto value = backend.call({{"op", "inspect"}, {"path", path}});
            heading->setText(path);
            output->setPlainText(QString::fromUtf8(QJsonDocument(value.toObject()).toJson(QJsonDocument::Indented)));
            topTabs->setCurrentIndex(1);
            status->setText("Observation only; document text never executes.");
            return true;
        } catch (const std::exception &e) {
            error(e);
            return false;
        }
    }

    bool inspectSelected() {
        if (!selection || !selection->textCursor().hasSelection()) {
            status->setText("Select exactly one resource path in a text pane.");
            return false;
        }
        return inspect(selection->textCursor().selectedText().trimmed());
    }

    bool openFile(const QString &relPath) {
        try {
            if (!smoke && fileDirty &&
                QMessageBox::question(this, "Unsaved file", "Discard unsaved changes in current editor file?") != QMessageBox::Yes) {
                return false;
            }
            const auto res = backend.call({{"op", "fs_read"}, {"rel_path", relPath}}).toObject();
            openFileRel = res.value("rel_path").toString();
            openFileSha = res.value("sha256").toString();
            editor->blockSignals(true);
            editor->setPlainText(res.value("content").toString());
            editor->blockSignals(false);
            fileDirty = false;
            editorPathLabel->setText(openFileRel);
            if (openFileRel.startsWith("projects/")) {
                activeProject = openFileRel.mid(9).section('/', 0, 0);
            }
            topTabs->setCurrentIndex(0);
            updateHeader();
            saveSession();
            status->setText(QString("Opened %1 (%2 bytes).").arg(openFileRel).arg(res.value("bytes").toInt()));
            return true;
        } catch (const std::exception &e) {
            error(e);
            return false;
        }
    }

    bool saveCurrentFile() {
        try {
            if (openFileRel.isEmpty()) throw std::runtime_error("No file open in Editor");
            QJsonObject req{
                {"op", "fs_write"},
                {"rel_path", openFileRel},
                {"content", editor->toPlainText()},
            };
            if (!openFileSha.isEmpty()) req.insert("expected_sha256", openFileSha);
            const auto res = backend.call(req).toObject();
            openFileSha = res.value("sha256").toString();
            fileDirty = false;
            updateHeader();
            saveSession();
            status->setText(QString("Saved %1 (%2 bytes).").arg(openFileRel).arg(res.value("bytes").toInt()));
            return true;
        } catch (const std::exception &e) {
            error(e);
            return false;
        }
    }

    bool saveNotes() {
        try {
            if (!notesLoaded) throw std::runtime_error("Notes were not loaded; refusing overwrite");
            auto proposed = notes();
            backend.call({{"op", "save"}, {"notes", proposed}});
            savedNotes = proposed;
            status->setText("Notes saved explicitly.");
            return true;
        } catch (const std::exception &e) {
            error(e);
            return false;
        }
    }

    bool saveSession() {
        try {
            QJsonArray rec;
            for (const auto &c : recentCommands) rec.append(c);
            QJsonObject sess{
                {"active_project", activeProject},
                {"open_file", openFileRel},
                {"last_cwd", currentDirRel.isEmpty() ? QStringLiteral("projects") : currentDirRel},
                {"recent_commands", rec},
            };
            backend.call({{"op", "session_save"}, {"session", sess}});
            return true;
        } catch (const std::exception &e) {
            error(e);
            return false;
        }
    }

    void createProjectPrompt() {
        bool ok = false;
        const QString name = QInputDialog::getText(this, "New Project", "Project name:", QLineEdit::Normal, "hello", &ok).trimmed();
        if (!ok || name.isEmpty()) return;
        const QStringList templates = {"c", "cpp", "rust", "python", "empty"};
        const QString tmpl = QInputDialog::getItem(this, "Project Template", "Template:", templates, 0, false, &ok);
        if (!ok) return;
        try {
            const auto res = backend.call({{"op", "project_create"}, {"name", name}, {"template", tmpl}}).toObject();
            refreshNamespace();
            refreshFiles(res.value("rel_path").toString());
            openFile(res.value("entry_file").toString());
        } catch (const std::exception &e) {
            error(e);
        }
    }

    void newFilePrompt() {
        bool ok = false;
        const QString base = currentDirRel.isEmpty() ? QStringLiteral("projects") : currentDirRel;
        const QString name = QInputDialog::getText(this, "New File", QString("File name inside %1:").arg(base), QLineEdit::Normal, "notes.txt", &ok).trimmed();
        if (!ok || name.isEmpty()) return;
        const QString rel = base + "/" + name;
        try {
            backend.call({{"op", "fs_write"}, {"rel_path", rel}, {"content", ""}, {"create_only", true}});
            refreshFiles(currentDirRel);
            openFile(rel);
        } catch (const std::exception &e) {
            error(e);
        }
    }

    void newDirPrompt() {
        bool ok = false;
        const QString base = currentDirRel.isEmpty() ? QStringLiteral("projects") : currentDirRel;
        const QString name = QInputDialog::getText(this, "New Directory", QString("Directory name inside %1:").arg(base), QLineEdit::Normal, "src", &ok).trimmed();
        if (!ok || name.isEmpty()) return;
        try {
            backend.call({{"op", "fs_mkdir"}, {"rel_path", base + "/" + name}});
            refreshFiles(currentDirRel);
        } catch (const std::exception &e) {
            error(e);
        }
    }

    bool startExplicitCommand(const QString &cmd, const QString &cwdRel) {
        try {
            const QString trimmed = cmd.trimmed();
            if (trimmed.isEmpty()) throw std::runtime_error("Enter a command to execute");
            const QString useCwd = cwdRel.isEmpty() ? QStringLiteral("projects") : cwdRel;
            const auto res = backend.call({
                {"op", "run_start"},
                {"command", trimmed},
                {"cwd_rel", useCwd},
                {"mode", "shell"},
                {"timeout_secs", 60},
                {"source", "explicit-user-action"},
            }).toObject();
            activeRunId = res.value("run_id").toString();
            recentCommands.removeAll(trimmed);
            recentCommands.prepend(trimmed);
            while (recentCommands.size() > 20) recentCommands.removeLast();
            saveSession();
            bottomTabs->setCurrentIndex(1);
            runPollTimer->start();
            pollActiveRun();
            status->setText(QString("Started run %1 in %2.").arg(activeRunId, useCwd));
            return true;
        } catch (const std::exception &e) {
            error(e);
            return false;
        }
    }

    QString pollActiveRun() {
        if (activeRunId.isEmpty()) return {};
        try {
            const auto res = backend.call({{"op", "run_poll"}, {"run_id", activeRunId}}).toObject();
            const QString st = res.value("status").toString();
            const int rc = res.value("exit_code").isNull() ? -1 : res.value("exit_code").toInt();
            const double elapsed = res.value("elapsed_secs").toDouble();
            runOutput->setPlainText(
                QString("[%1 | status=%2 | exit=%3 | %4s]\n%5")
                    .arg(res.value("command").toString(), st)
                    .arg(rc)
                    .arg(elapsed, 0, 'f', 2)
                    .arg(res.value("output").toString()));
            if (st != "running") {
                runPollTimer->stop();
            }
            refreshRunsList();
            return st;
        } catch (const std::exception &e) {
            runPollTimer->stop();
            error(e);
            return QStringLiteral("error");
        }
    }

    void stopActiveRun() {
        if (activeRunId.isEmpty()) return;
        try {
            backend.call({{"op", "run_stop"}, {"run_id", activeRunId}});
            pollActiveRun();
        } catch (const std::exception &e) {
            error(e);
        }
    }

    void refreshRunsList() {
        try {
            const auto rows = backend.call({{"op", "run_list"}}).toArray();
            runsList->clear();
            for (const auto &r : rows) {
                const auto o = r.toObject();
                const QString rcStr = o.value("exit_code").isNull() ? QStringLiteral("-") : QString::number(o.value("exit_code").toInt());
                auto *item = new QListWidgetItem(
                    QString("%1 [%2 rc=%3] %4").arg(o.value("run_id").toString(), o.value("status").toString(), rcStr, o.value("command").toString()),
                    runsList);
                item->setData(Qt::UserRole, o.value("run_id").toString());
            }
        } catch (const std::exception &) {
        }
    }

    void planJob() {
        if (activeProject.isEmpty()) {
            status->setText("Open or select a project before planning a COMOS-S job.");
            return;
        }
        try {
            QJsonArray argv{"make", "all"};
            const QString typed = cmdInput->text().trimmed();
            if (!typed.isEmpty()) {
                argv = QJsonArray::fromStringList(typed.split(' ', Qt::SkipEmptyParts));
            }
            const auto plan = backend.call({
                {"op", "job_plan"},
                {"project_rel", QString("projects/%1").arg(activeProject)},
                {"argv", argv},
            }).toObject();
            heading->setText(QString("Job Plan: projects/%1").arg(activeProject));
            output->setPlainText(QString::fromUtf8(QJsonDocument(plan).toJson(QJsonDocument::Indented)));
            topTabs->setCurrentIndex(1);
            status->setText("Generated comos.job.plan.v1 (local execution or future COMOS-S delegation).");
        } catch (const std::exception &e) {
            error(e);
        }
    }

    void addSnapshot() {
        auto file = QFileDialog::getOpenFileName(this, "Import offline observation", "/usr/share/comos-w", "JSON (*.json)");
        if (file.isEmpty()) return;
        try {
            auto path = backend.call({{"op", "import"}, {"file", file}}).toString();
            refreshNamespace();
            inspect(path);
            status->setText("Imported snapshot: unverified identity, unknown availability.");
        } catch (const std::exception &e) {
            error(e);
        }
    }

    bool saveWork() {
        if (fileDirty && !saveCurrentFile()) return false;
        if (notesLoaded && notes() != savedNotes && !saveNotes()) return false;
        return saveSession();
    }

    bool prepareExit() {
        if (!smoke && (fileDirty || (notesLoaded && notes() != savedNotes))) {
            const auto choice = QMessageBox::warning(this, "Unsaved work",
                "Save changes before ending the session?",
                QMessageBox::Save | QMessageBox::Discard | QMessageBox::Cancel,
                QMessageBox::Save);
            if (choice == QMessageBox::Cancel) return false;
            if (choice == QMessageBox::Save && !saveWork()) return false;
        }
        if (!saveSession()) return false;
        try {
            runPollTimer->stop();
            backend.call({{"op", "run_stop_all"}});
        } catch (const std::exception &e) {
            error(e);
            return false;
        }
        pty->stopShell();
        return true;
    }

    void lifecycle(int code, const QString &label) {
        if (QMessageBox::question(this, label,
                label + "? All running development tasks will be stopped.",
                QMessageBox::Yes | QMessageBox::No, QMessageBox::No) != QMessageBox::Yes) return;
        if (prepareExit()) QCoreApplication::exit(code);
    }

    void installMenus(QVBoxLayout *layout) {
        auto *bar = new QMenuBar(this);
        bar->setNativeMenuBar(false);
        layout->setMenuBar(bar);
        auto *sys = bar->addMenu("&System");
        sys->addAction("System information", this, [this] { inspect("/local"); });
        sys->addAction("Save session", this, [this] { if (saveWork()) status->setText("Session saved"); });
        sys->addSeparator();
        sys->addAction("Restart workspace", this, [this] { lifecycle(40, "Restart workspace"); });
        sys->addAction("Exit to console", this, [this] { lifecycle(41, "Exit to console"); });
        sys->addAction("Reboot system", this, [this] { lifecycle(42, "Reboot system"); });
        sys->addAction("Power off", this, [this] { lifecycle(43, "Power off"); });
        auto *file = bar->addMenu("&File");
        file->addAction("New project", this, [this] { createProjectPrompt(); });
        file->addAction("New file", this, [this] { newFilePrompt(); });
        file->addAction("New directory", this, [this] { newDirPrompt(); });
        file->addAction("Save file", this, [this] { saveCurrentFile(); });
        auto *edit = bar->addMenu("&Edit");
        edit->addAction("Undo", this, [this] { editor->undo(); });
        edit->addAction("Redo", this, [this] { editor->redo(); });
        edit->addAction("Copy", this, [this] { if (auto *w = qobject_cast<QPlainTextEdit *>(QApplication::focusWidget())) w->copy(); else editor->copy(); });
        edit->addAction("Paste into editor", this, [this] { editor->paste(); });
        auto *view = bar->addMenu("&View");
        view->addAction("Files", this, [this] { leftTabs->setCurrentIndex(1); });
        view->addAction("Namespace", this, [this] { leftTabs->setCurrentIndex(0); });
        view->addAction("Editor", this, [this] { topTabs->setCurrentIndex(0); editor->setFocus(); });
        view->addAction("Terminal", this, [this] { bottomTabs->setCurrentIndex(0); pty->focusTerminal(); });
        view->addAction("Processes", this, [this] { bottomTabs->setCurrentIndex(1); refreshRunsList(); });
        auto *tools = bar->addMenu("&Tools");
        tools->addAction("Packages", this, [this] { inspect("/pkg"); });
        tools->addAction("Toolchains", this, [this] { inspect("/dev/toolchains"); });
        tools->addAction("Import observation", this, [this] { addSnapshot(); });
        auto *help = bar->addMenu("&Help");
        help->addAction("About", this, [this] { QMessageBox::information(this, "COMOS-W", "Native development workspace.\nSimples e leve. Sempre pronto. Sempre incompleto."); });
    }

protected:
    void closeEvent(QCloseEvent *event) override {
        event->ignore();
        lifecycle(41, "Exit to console");
    }

public:
    explicit Seat(bool testing) : smoke(testing) {
        setWindowTitle("COMOS-W / Native Development Environment");
        auto *layout = new QVBoxLayout(this);

        topBar = new QLabel("COMOS-W  /  Native Dev Environment");
        topBar->setTextFormat(Qt::PlainText);
        topBar->setStyleSheet("background:#c1e3df;padding:7px;font-weight:bold");
        layout->addWidget(topBar);
        installMenus(layout);

        auto *split = new QSplitter;
        layout->addWidget(split, 1);

        // Left pane
        leftTabs = new QTabWidget;
        split->addWidget(leftTabs);

        auto *nsWidget = new QWidget;
        auto *nsLayout = new QVBoxLayout(nsWidget);
        resources = new QListWidget;
        nsLayout->addWidget(resources, 1);
        auto addNsBtn = [this, nsLayout](const QString &label, auto fn) {
            auto *b = new QPushButton(label);
            nsLayout->addWidget(b);
            connect(b, &QPushButton::clicked, this, fn);
        };
        addNsBtn("Inspect resource", [this] {
            if (auto *i = resources->currentItem()) inspect(i->data(Qt::UserRole).toString());
        });
        addNsBtn("Inspect selected text (Ctrl+I)", [this] { inspectSelected(); });
        addNsBtn("Import snapshot", [this] { addSnapshot(); });
        addNsBtn("Save notes", [this] { saveNotes(); });
        leftTabs->addTab(nsWidget, "Namespace");

        auto *fsWidget = new QWidget;
        auto *fsLayout = new QVBoxLayout(fsWidget);
        fsPathLabel = new QLabel("Dir: /");
        fsPathLabel->setTextFormat(Qt::PlainText);
        fsLayout->addWidget(fsPathLabel);
        auto *fsBtns = new QHBoxLayout;
        auto addFsBtn = [fsBtns, this](const QString &lbl, auto fn) {
            auto *b = new QPushButton(lbl);
            fsBtns->addWidget(b);
            connect(b, &QPushButton::clicked, this, fn);
        };
        addFsBtn("Up", [this] {
            if (currentDirRel.isEmpty()) return;
            const int idx = currentDirRel.lastIndexOf('/');
            refreshFiles(idx > 0 ? currentDirRel.left(idx) : QString());
        });
        addFsBtn("Refresh", [this] { refreshFiles(currentDirRel); });
        fsLayout->addLayout(fsBtns);

        auto *fsCreateBtns = new QHBoxLayout;
        auto addCrBtn = [fsCreateBtns, this](const QString &lbl, auto fn) {
            auto *b = new QPushButton(lbl);
            fsCreateBtns->addWidget(b);
            connect(b, &QPushButton::clicked, this, fn);
        };
        addCrBtn("New Project", [this] { createProjectPrompt(); });
        addCrBtn("New File", [this] { newFilePrompt(); });
        addCrBtn("New Dir", [this] { newDirPrompt(); });
        fsLayout->addLayout(fsCreateBtns);

        filesList = new QListWidget;
        fsLayout->addWidget(filesList, 1);
        leftTabs->addTab(fsWidget, "Files");
        leftTabs->setCurrentIndex(1);

        // Right pane: vertical splitter (Editor/Inspector/Notes on top, PTY/Runner on bottom)
        auto *right = new QSplitter(Qt::Vertical);
        split->addWidget(right);

        topTabs = new QTabWidget;
        right->addWidget(topTabs);

        auto *editorTab = new QWidget;
        auto *edLayout = new QVBoxLayout(editorTab);
        auto *edHdr = new QHBoxLayout;
        editorPathLabel = new QLabel("(no file open)");
        editorPathLabel->setTextFormat(Qt::PlainText);
        edHdr->addWidget(editorPathLabel, 1);
        auto *saveFileBtn = new QPushButton("Save File (Ctrl+S)");
        auto *reloadFileBtn = new QPushButton("Reload");
        edHdr->addWidget(saveFileBtn);
        edHdr->addWidget(reloadFileBtn);
        edLayout->addLayout(edHdr);
        editor = new QPlainTextEdit;
        edLayout->addWidget(editor, 1);
        topTabs->addTab(editorTab, "Editor");

        auto *inspTab = new QWidget;
        auto *inspLayout = new QVBoxLayout(inspTab);
        heading = new QLabel("/local");
        heading->setTextFormat(Qt::PlainText);
        inspLayout->addWidget(heading);
        output = new QPlainTextEdit;
        output->setReadOnly(true);
        inspLayout->addWidget(output, 1);
        topTabs->addTab(inspTab, "Inspector");

        research = new QPlainTextEdit;
        hypotheses = new QPlainTextEdit;
        topTabs->addTab(research, "Research");
        topTabs->addTab(hypotheses, "Hypotheses");

        bottomTabs = new QTabWidget;
        right->addWidget(bottomTabs);

        pty = new PtyTerminalWidget;
        bottomTabs->addTab(pty, "Terminal (PTY)");

        auto *runTab = new QWidget;
        auto *runLayout = new QVBoxLayout(runTab);
        runCwdLabel = new QLabel("CWD: projects");
        runCwdLabel->setTextFormat(Qt::PlainText);
        runLayout->addWidget(runCwdLabel);
        auto *cmdBar = new QHBoxLayout;
        cmdInput = new QLineEdit;
        cmdInput->setPlaceholderText("Explicit command in dev workspace (e.g. make all, python3 main.py)...");
        auto *runBtn = new QPushButton("Run");
        auto *stopBtn = new QPushButton("Stop");
        auto *planBtn = new QPushButton("Plan Job");
        cmdBar->addWidget(cmdInput, 1);
        cmdBar->addWidget(runBtn);
        cmdBar->addWidget(stopBtn);
        cmdBar->addWidget(planBtn);
        runLayout->addLayout(cmdBar);

        auto *runSplit = new QSplitter;
        runsList = new QListWidget;
        runOutput = new QPlainTextEdit;
        runOutput->setReadOnly(true);
        runSplit->addWidget(runsList);
        runSplit->addWidget(runOutput);
        runSplit->setStretchFactor(0, 1);
        runSplit->setStretchFactor(1, 2);
        runLayout->addWidget(runSplit, 1);
        bottomTabs->addTab(runTab, "Run / Processes");

        const auto fixed = QFontDatabase::systemFont(QFontDatabase::FixedFont);
        for (auto *pane : {editor, output, research, hypotheses, runOutput}) {
            pane->setFont(fixed);
            pane->setStyleSheet("background:#f5f3e6;color:#162b2b");
            connect(pane, &QPlainTextEdit::selectionChanged, this, [this, pane] {
                if (pane->textCursor().hasSelection()) selection = pane;
            });
        }
        resources->setFont(fixed);
        filesList->setFont(fixed);
        runsList->setFont(fixed);

        status = new QLabel("Starting");
        status->setTextFormat(Qt::PlainText);
        status->setWordWrap(true);
        layout->addWidget(status);

        runPollTimer = new QTimer(this);
        runPollTimer->setInterval(750);
        connect(runPollTimer, &QTimer::timeout, this, [this] {
            if (bottomTabs->currentIndex() == 1) pollActiveRun();
        });
        connect(bottomTabs, &QTabWidget::currentChanged, this, [this](int index) {
            if (index == 0) pty->focusTerminal();
            else if (!activeRunId.isEmpty()) pollActiveRun();
        });

        connect(saveFileBtn, &QPushButton::clicked, this, [this] { saveCurrentFile(); });
        connect(reloadFileBtn, &QPushButton::clicked, this, [this] {
            if (!openFileRel.isEmpty()) {
                openFile(openFileRel);
            }
        });
        connect(editor, &QPlainTextEdit::textChanged, this, [this] {
            if (!openFileRel.isEmpty()) {
                fileDirty = true;
                updateHeader();
            }
        });
        connect(filesList, &QListWidget::itemActivated, this, [this](QListWidgetItem *item) {
            const QString rel = item->data(Qt::UserRole).toString();
            const QString kind = item->data(Qt::UserRole + 1).toString();
            if (kind == "dir") {
                refreshFiles(rel);
            } else {
                openFile(rel);
            }
        });
        connect(resources, &QListWidget::itemActivated, this, [this](QListWidgetItem *i) {
            inspect(i->data(Qt::UserRole).toString());
        });
        connect(runBtn, &QPushButton::clicked, this, [this] { startExplicitCommand(cmdInput->text(), currentDirRel); });
        connect(cmdInput, &QLineEdit::returnPressed, this, [this] { startExplicitCommand(cmdInput->text(), currentDirRel); });
        connect(stopBtn, &QPushButton::clicked, this, [this] { stopActiveRun(); });
        connect(planBtn, &QPushButton::clicked, this, [this] { planJob(); });
        connect(runsList, &QListWidget::itemActivated, this, [this](QListWidgetItem *i) {
            activeRunId = i->data(Qt::UserRole).toString();
            pollActiveRun();
        });

        auto *inspectKey = new QShortcut(QKeySequence("Ctrl+I"), this);
        connect(inspectKey, &QShortcut::activated, this, [this] { inspectSelected(); });
        auto *saveKey = new QShortcut(QKeySequence("Ctrl+S"), this);
        connect(saveKey, &QShortcut::activated, this, [this] {
            if (topTabs->currentIndex() == 0 && !openFileRel.isEmpty()) {
                saveCurrentFile();
            } else {
                saveNotes();
            }
        });

        split->setStretchFactor(0, 1);
        split->setStretchFactor(1, 3);
        right->setStretchFactor(0, 3);
        right->setStretchFactor(1, 2);

        const auto info = backend.call({{"op", "dev_info"}}).toObject();
        devRoot = info.value("dev_root").toString();

        refreshNamespace();
        inspect("/local");
        try {
            savedNotes = backend.call({{"op", "load"}}).toObject();
            research->setPlainText(savedNotes.value("research").toString());
            hypotheses->setPlainText(savedNotes.value("hypotheses").toString());
            notesLoaded = true;
        } catch (const std::exception &e) {
            error(e);
        }

        // Load saved dev session (never executes any recent command automatically)
        QString initialDir = QStringLiteral("projects");
        try {
            const auto sess = backend.call({{"op", "session_load"}}).toObject();
            activeProject = sess.value("active_project").toString();
            const QString lastCwd = sess.value("last_cwd").toString();
            if (!lastCwd.isEmpty()) initialDir = lastCwd;
            for (const auto &v : sess.value("recent_commands").toArray()) {
                recentCommands.append(v.toString());
            }
            refreshFiles(initialDir);
            const QString lastFile = sess.value("open_file").toString();
            if (!lastFile.isEmpty()) {
                openFile(lastFile);
            }
        } catch (const std::exception &) {
            refreshFiles(initialDir);
        }

        pty->startShell(devRoot);
        updateHeader();
        resize(1024, 700);
    }

    bool selfTest() {
        if (!notesLoaded || !inspect("/local/memory") || !output->toPlainText().contains("physical_bytes")) return false;
        research->setPlainText("/local/cpu");
        research->selectAll();
        selection = research;
        if (!inspectSelected() || !output->toPlainText().contains("cpu_online")) return false;
        research->setPlainText("/local/cpu; id");
        research->selectAll();
        selection = research;
        if (inspectSelected()) return false;

        // 1. Create project, edit & save code, verify reload
        const auto created = backend.call({{"op", "project_create"}, {"name", "smoke_proj"}, {"template", "python"}}).toObject();
        const QString entry = created.value("entry_file").toString();
        refreshFiles("projects/smoke_proj");
        if (!openFile(entry)) return false;
        editor->setPlainText("print(\"COMOS_SMOKE_EDITED\")\n");
        if (!saveCurrentFile()) return false;
        const auto reloaded = backend.call({{"op", "fs_read"}, {"rel_path", entry}}).toObject();
        if (!reloaded.value("content").toString().contains("COMOS_SMOKE_EDITED")) return false;

        // 2. Explicit command execution & completion check
        if (!startExplicitCommand("python3 main.py", "projects/smoke_proj")) return false;
        QElapsedTimer timer;
        timer.start();
        QString runState = QStringLiteral("running");
        while (runState == "running" && timer.elapsed() < 5000) {
            QCoreApplication::processEvents(QEventLoop::AllEvents, 50);
            runState = pollActiveRun();
        }
        if (runState != "exited" || !runOutput->toPlainText().contains("COMOS_SMOKE_EDITED")) return false;

        // 3. Real PTY terminal verification
        if (!pty->isRunning()) return false;
        if (!pty->sendInput("echo COMOS_PTY_OK")) return false;
        timer.restart();
        while (!pty->outputText().contains("COMOS_PTY_OK") && timer.elapsed() < 5000) {
            QCoreApplication::processEvents(QEventLoop::AllEvents, 50);
        }
        if (!pty->outputText().contains("COMOS_PTY_OK")) {
            pty->stopShell();
            return false;
        }
        saveSession();
        pty->stopShell();
        return true;
    }

    bool verifyRestore() {
        const bool ok = activeProject == QStringLiteral("smoke_proj")
            && openFileRel == QStringLiteral("projects/smoke_proj/main.py")
            && editor->toPlainText().contains(QStringLiteral("COMOS_SMOKE_EDITED"))
            && pty->isRunning();
        pty->stopShell();
        return ok;
    }
};
} // namespace

int main(int argc, char **argv) {
    QApplication app(argc, argv);
    try {
        const bool smoke = app.arguments().contains("--smoke");
        const bool restore = app.arguments().contains("--smoke-restore");
        Seat seat(smoke || restore);
        if (smoke) return seat.selfTest() ? 0 : 1;
        if (restore) return seat.verifyRestore() ? 0 : 1;
        seat.showFullScreen();
        return app.exec();
    } catch (const std::exception &e) {
        qCritical("COMOS-W: %s", e.what());
        return 1;
    }
}
