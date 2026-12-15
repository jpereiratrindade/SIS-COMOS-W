// SPDX-License-Identifier: GPL-3.0-only
// Native experimental text seat. No shell, no network, no privileged actions.
#include <QApplication>
#include <QCloseEvent>
#include <QElapsedTimer>
#include <QFontDatabase>
#include <QFileDialog>
#include <QHBoxLayout>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QListWidget>
#include <QMessageBox>
#include <QPlainTextEdit>
#include <QProcess>
#include <QPushButton>
#include <QShortcut>
#include <QSplitter>
#include <QTabWidget>
#include <QTextCursor>
#include <QKeySequence>
#include <QDebug>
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
        child.start(QStringLiteral("/usr/bin/python3"),
                    {QStringLiteral("-B"), QStringLiteral("/usr/lib/comos-w/native_bridge.py")});
        if (!child.waitForStarted(5000)) throw std::runtime_error("Backend did not start");
    }
    ~Backend() {
        child.closeWriteChannel();
        if (!child.waitForFinished(1000)) { child.kill(); child.waitForFinished(1000); }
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
                child.kill(); child.waitForFinished(1000);
                throw std::runtime_error("Backend timeout or framing error; restart the seat");
            }
        }
        const QByteArray reply = child.readLine(limit + 1);
        QJsonParseError err;
        const auto parsed = QJsonDocument::fromJson(reply, &err);
        if (reply.size() > limit || !reply.endsWith('\n') || err.error != QJsonParseError::NoError || !parsed.isObject()) {
            child.kill(); child.waitForFinished(1000);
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
    QListWidget *resources = nullptr;
    QLabel *heading = nullptr, *status = nullptr;
    QPlainTextEdit *output = nullptr, *research = nullptr, *hypotheses = nullptr;
    QPlainTextEdit *selection = nullptr;
    QJsonObject saved;
    bool loaded = false;
    bool smoke = false;
    QJsonObject notes() const {
        return {{"research", research->toPlainText()}, {"hypotheses", hypotheses->toPlainText()}};
    }
    void error(const std::exception &e) { status->setText(QStringLiteral("Refused: ") + QString::fromUtf8(e.what())); }
    void refresh() {
        const auto rows = backend.call({{"op","list"}}).toArray();
        resources->clear();
        for (const auto &row : rows) {
            const auto obj = row.toObject();
            auto *item = new QListWidgetItem(obj.value("label").toString(), resources);
            item->setData(Qt::UserRole, obj.value("path").toString());
        }
    }
    bool inspect(QString path) {
        try {
            auto value = backend.call({{"op","inspect"},{"path",path}});
            heading->setText(path);
            output->setPlainText(QString::fromUtf8(QJsonDocument(value.toObject()).toJson(QJsonDocument::Indented)));
            status->setText("Local observation or offline snapshot; no execution.");
            return true;
        } catch (const std::exception &e) { error(e); return false; }
    }
    bool save() {
        try {
            if (!loaded) throw std::runtime_error("State was not loaded; refusing overwrite");
            auto proposed = notes();
            backend.call({{"op","save"},{"notes",proposed}});
            saved = proposed;
            status->setText("Notes saved explicitly.");
            return true;
        } catch (const std::exception &e) { error(e); return false; }
    }
    bool inspectSelected() {
        if (!selection || !selection->textCursor().hasSelection()) {
            status->setText("Select exactly one resource path in a text pane."); return false;
        }
        return inspect(selection->textCursor().selectedText().trimmed());
    }
    void addSnapshot() {
        auto file = QFileDialog::getOpenFileName(this, "Import offline observation", "/usr/share/comos-w", "JSON (*.json)");
        if (file.isEmpty()) return;
        try {
            auto path = backend.call({{"op","import"},{"file",file}}).toString();
            refresh(); inspect(path);
            status->setText("Imported snapshot: unverified identity, unknown availability.");
        } catch (const std::exception &e) { error(e); }
    }
protected:
    void closeEvent(QCloseEvent *event) override {
        if (!smoke && notes() != saved && QMessageBox::question(this,"Unsaved notes","Discard unsaved changes?") != QMessageBox::Yes) {
            event->ignore(); return;
        }
        event->accept();
    }
public:
    explicit Seat(bool testing) : smoke(testing) {
        setWindowTitle("COMOS-W / Native text workspace / EXP02-W-A");
        auto *layout = new QVBoxLayout(this);
        auto *bar = new QLabel("COMOS-W   /   Native workspace   |   Linux   |   Offline");
        bar->setStyleSheet("background:#c1e3df;padding:7px;font-weight:bold");
        layout->addWidget(bar);
        auto *split = new QSplitter;
        layout->addWidget(split,1);
        auto *left = new QWidget;
        auto *lv = new QVBoxLayout(left);
        lv->addWidget(new QLabel("Resources / Namespace"));
        resources = new QListWidget;
        lv->addWidget(resources,1);
        split->addWidget(left);
        auto *right = new QSplitter(Qt::Vertical);
        split->addWidget(right);
        auto *top = new QWidget;
        auto *tv = new QVBoxLayout(top);
        heading = new QLabel("/local"); heading->setTextFormat(Qt::PlainText);
        tv->addWidget(heading);
        output = new QPlainTextEdit; output->setReadOnly(true);
        tv->addWidget(output,1); right->addWidget(top);
        auto *tabs = new QTabWidget;
        research = new QPlainTextEdit; hypotheses = new QPlainTextEdit;
        tabs->addTab(research,"Research"); tabs->addTab(hypotheses,"Hypotheses");
        right->addWidget(tabs);
        const auto fixed = QFontDatabase::systemFont(QFontDatabase::FixedFont);
        for (auto *pane : {output,research,hypotheses}) {
            pane->setFont(fixed);
            pane->setStyleSheet("background:#f5f3e6;color:#162b2b");
            connect(pane,&QPlainTextEdit::selectionChanged,this,[this,pane]{
                if (pane->textCursor().hasSelection()) selection = pane;
            });
        }
        resources->setFont(fixed);
        status = new QLabel("Starting"); status->setTextFormat(Qt::PlainText); status->setWordWrap(true);
        layout->addWidget(status);
        auto button = [this,lv](const QString &label, auto fn){
            auto *b = new QPushButton(label); lv->addWidget(b); connect(b,&QPushButton::clicked,this,fn);
        };
        button("Inspect resource",[this]{ if (auto *i = resources->currentItem()) inspect(i->data(Qt::UserRole).toString()); });
        button("Inspect selected text",[this]{ inspectSelected(); });
        button("Import snapshot",[this]{ addSnapshot(); });
        button("Save notes",[this]{ save(); });
        button("Close workspace",[this]{ close(); });
        connect(resources,&QListWidget::itemActivated,this,[this](QListWidgetItem *i){ inspect(i->data(Qt::UserRole).toString()); });
        auto *inspectKey = new QShortcut(QKeySequence("Ctrl+I"),this);
        connect(inspectKey,&QShortcut::activated,this,[this]{ inspectSelected(); });
        auto *saveKey = new QShortcut(QKeySequence("Ctrl+S"),this);
        connect(saveKey,&QShortcut::activated,this,[this]{ save(); });
        split->setStretchFactor(0,1); split->setStretchFactor(1,3);
        right->setStretchFactor(0,3); right->setStretchFactor(1,2);
        refresh(); inspect("/local");
        try {
            saved = backend.call({{"op","load"}}).toObject();
            research->setPlainText(saved.value("research").toString());
            hypotheses->setPlainText(saved.value("hypotheses").toString());
            loaded = true;
        } catch (const std::exception &e) { error(e); }
        resize(960,640);
    }
    bool selfTest() {
        // The smoke check is non-destructive: it never saves or overwrites notes.
        if (!loaded || !inspect("/local/memory") || !output->toPlainText().contains("physical_bytes")) return false;
        research->setPlainText("/local/cpu"); research->selectAll(); selection = research;
        if (!inspectSelected() || !output->toPlainText().contains("cpu_online")) return false;
        research->setPlainText("/local/cpu; id"); research->selectAll(); selection = research;
        return !inspectSelected();
    }
};
}

int main(int argc, char **argv) {
    QApplication app(argc,argv);
    try {
        const bool smoke = app.arguments().contains("--smoke");
        Seat seat(smoke);
        if (smoke) return seat.selfTest() ? 0 : 1;
        seat.showFullScreen();
        return app.exec();
    } catch (const std::exception &e) { qCritical("COMOS-W: %s",e.what()); return 1; }
}
