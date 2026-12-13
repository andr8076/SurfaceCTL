#include <QGuiApplication>
#include <QQuickView>
#include <QQuickItem>
#include <QScreen>
#include <QPointer>
#include <QTimer>
#include <QDBusConnection>
#include <QDBusInterface>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDBusServiceWatcher>
#include <QDBusMessage>
#include <QDebug>
#include <QProcess>
#include <unistd.h>
#include <LayerShellQt/Window>

static const QString service = QStringLiteral("com.gundulabs.Gaze");
static const QString path = QStringLiteral("/com/gundulabs/Gaze");

static QString sessionProperty(const QString &session, const QString &property) {
    QProcess process;
    process.start(QStringLiteral("/usr/bin/loginctl"),
                  {QStringLiteral("show-session"), session, QStringLiteral("-p"),
                   property, QStringLiteral("--value")});
    if (!process.waitForFinished(2500) || process.exitStatus() != QProcess::NormalExit ||
        process.exitCode() != 0) return {};
    return QString::fromUtf8(process.readAllStandardOutput()).trimmed();
}

static bool activeLocalWaylandSession() {
    QProcess process;
    process.start(QStringLiteral("/usr/bin/loginctl"),
                  {QStringLiteral("show-seat"), QStringLiteral("seat0"),
                   QStringLiteral("-p"), QStringLiteral("ActiveSession"),
                   QStringLiteral("--value")});
    if (!process.waitForFinished(2500) || process.exitStatus() != QProcess::NormalExit ||
        process.exitCode() != 0) return false;
    const auto session = QString::fromUtf8(process.readAllStandardOutput()).trimmed();
    return !session.isEmpty() &&
           sessionProperty(session, QStringLiteral("User")) == QString::number(getuid()) &&
           sessionProperty(session, QStringLiteral("Active")) == QStringLiteral("yes") &&
           sessionProperty(session, QStringLiteral("Remote")) == QStringLiteral("no") &&
           sessionProperty(session, QStringLiteral("Seat")) == QStringLiteral("seat0") &&
           sessionProperty(session, QStringLiteral("Type")) == QStringLiteral("wayland");
}

class Cue : public QObject {
    Q_OBJECT
public:
    explicit Cue(bool preview) : m_preview(preview) {
        m_view.setFlags(Qt::FramelessWindowHint | Qt::WindowTransparentForInput |
                        Qt::WindowDoesNotAcceptFocus | Qt::Tool);
        m_view.setColor(Qt::transparent);
        m_view.setResizeMode(QQuickView::SizeRootObjectToView);
        m_view.resize(218, 52);
        m_view.setSource(QUrl(QStringLiteral("qrc:/Cue.qml")));
        if (m_view.status() != QQuickView::Ready) qFatal("Unable to load camera cue");
        m_layer = LayerShellQt::Window::get(&m_view);
        m_layer->setScope(QStringLiteral("surface-gaze-cue"));
        m_layer->setLayer(LayerShellQt::Window::LayerOverlay);
        m_layer->setKeyboardInteractivity(LayerShellQt::Window::KeyboardInteractivityNone);
        m_layer->setActivateOnShow(false);
        m_layer->setExclusiveZone(-1);
        m_layer->setCloseOnDismissed(false);
        m_layer->setDesiredSize(m_view.size());
        m_timer.setSingleShot(true);
        connect(&m_timer, &QTimer::timeout, this, &Cue::fadeOut);
        m_fadeTimer.setSingleShot(true);
        connect(&m_fadeTimer, &QTimer::timeout, this, &Cue::hide);
        m_registerTimer.setSingleShot(true);
        connect(&m_registerTimer, &QTimer::timeout, this, &Cue::registerCue);
        connect(qApp, &QGuiApplication::screenAdded, this, [this](QScreen *) { place(); });
        connect(qApp, &QGuiApplication::screenRemoved, this, [this](QScreen *) { hide(); });
        place();
        if (m_preview) {
            m_locked = false;
            QTimer::singleShot(400, this, [this] { state(1, QStringLiteral("searching")); });
            QTimer::singleShot(2200, this, [this] { state(1, QStringLiteral("analyzing")); });
            QTimer::singleShot(3600, this, [this] { state(1, QStringLiteral("matched")); });
            QTimer::singleShot(4700, qApp, &QCoreApplication::quit);
            return;
        }

        auto sys = QDBusConnection::systemBus();
        if (!sys.connect(service, path, service, QStringLiteral("DesktopScanState"),
                         this, SLOT(state(qulonglong,QString)))) qFatal("Cannot subscribe to Gaze cue");
        auto watcher = new QDBusServiceWatcher(service, sys, QDBusServiceWatcher::WatchForOwnerChange, this);
        connect(watcher, &QDBusServiceWatcher::serviceOwnerChanged, this,
                [this](const QString &, const QString &, const QString &owner) {
                    hide(); m_serial = 0; m_ended = false; m_registered = false; ++m_registrationEpoch; m_registerPending = false;
                    if (!owner.isEmpty()) { m_retries = 0; registerCue(); }
                });
        auto session = QDBusConnection::sessionBus();
        session.connect(QStringLiteral("org.freedesktop.ScreenSaver"), QStringLiteral("/ScreenSaver"),
                        QStringLiteral("org.freedesktop.ScreenSaver"), QStringLiteral("ActiveChanged"),
                        this, SLOT(lockChanged(bool)));
        auto lockWatcher = new QDBusServiceWatcher(QStringLiteral("org.freedesktop.ScreenSaver"), session,
                           QDBusServiceWatcher::WatchForOwnerChange, this);
        connect(lockWatcher, &QDBusServiceWatcher::serviceOwnerChanged, this,
                [this](const QString &, const QString &, const QString &owner) {
                    lockChanged(true);
                    if (!owner.isEmpty()) refreshLock();
                });
        sys.connect(QStringLiteral("org.freedesktop.login1"), QStringLiteral("/org/freedesktop/login1"),
                    QStringLiteral("org.freedesktop.login1.Manager"), QStringLiteral("PrepareForSleep"),
                    this, SLOT(sleepChanged(bool)));
        refreshLock();
    }

private Q_SLOTS:
    void lockChanged(bool locked) {
        ++m_lockEpoch;
        m_locked = locked;
        if (locked) { m_ended = true; hide(); }
        else { m_registered = false; m_retries = 0; registerCue(); }
    }
    void sleepChanged(bool sleeping) {
        lockChanged(true);
        if (!sleeping) refreshLock();
    }
    void state(qulonglong serial, const QString &phase) {
        if (serial < m_serial) return;
        if (serial > m_serial) { hide(); m_serial = serial; m_ended = false; }
        if (m_locked) { m_ended = true; hide(); return; }
        if (m_ended) return;
        if (phase == QStringLiteral("finished")) { fadeOut(); return; }
        if (phase != QStringLiteral("searching") && phase != QStringLiteral("analyzing") &&
            phase != QStringLiteral("position") && phase != QStringLiteral("dark") &&
            phase != QStringLiteral("matched")) return;
        if (!place()) return;
        m_fadeTimer.stop();
        m_view.rootObject()->setProperty("phase", phase);
        if (!m_view.isVisible()) m_view.show();
        m_view.rootObject()->setProperty("presented", true);
        m_timer.start(phase == QStringLiteral("matched") ? 650 : 15000);
        if (phase == QStringLiteral("matched")) m_ended = true;
        qInfo().noquote() << "Desktop camera cue:" << phase;
    }
private:
    void refreshLock() {
        const auto epoch = ++m_lockEpoch;
        auto msg = QDBusMessage::createMethodCall(QStringLiteral("org.freedesktop.ScreenSaver"),
                         QStringLiteral("/ScreenSaver"), QStringLiteral("org.freedesktop.ScreenSaver"), QStringLiteral("GetActive"));
        auto pending = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(msg, 1500), this);
        connect(pending, &QDBusPendingCallWatcher::finished, this, [this,pending,epoch] {
            QDBusPendingReply<bool> reply = *pending;
            if (epoch == m_lockEpoch && !reply.isError()) lockChanged(reply.value());
            pending->deleteLater();
        });
    }
    void registerCue() {
        if (m_preview || m_locked || m_registered || m_registerPending) return;
        if (!activeLocalWaylandSession()) {
            m_registerTimer.start(5000);
            return;
        }
        m_registerPending = true;
        const auto epoch = m_registrationEpoch;
        auto msg = QDBusMessage::createMethodCall(service,path,service,QStringLiteral("RegisterDesktopCue"));
        auto pending = new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(msg, 1500), this);
        connect(pending, &QDBusPendingCallWatcher::finished, this, [this,pending,epoch] {
            QDBusPendingReply<> reply = *pending;
            if (epoch == m_registrationEpoch) {
                m_registerPending = false;
                if (reply.isError()) {
                    qWarning().noquote() << "Desktop cue registration:" << reply.error().message();
                    if (!m_locked && m_retries++ < 3) m_registerTimer.start(1000);
                } else {
                    m_registered = true;
                    qInfo() << "Registered desktop camera cue";
                }
            }
            pending->deleteLater();
        });
    }

    bool place() {
        QScreen *screen = nullptr;
        for (auto *s : qApp->screens()) if (s->name() == QStringLiteral("eDP-1")) { screen=s; break; }
        if (!screen) { hide(); return false; }
        if (m_view.screen() != screen) m_view.setScreen(screen);
        if (m_layer->screen() != screen) m_layer->setScreen(screen);
        if (m_screen != screen) {
            if (m_screen) disconnect(m_screen, nullptr, this, nullptr);
            m_screen = screen;
            connect(screen, &QScreen::orientationChanged, this, [this] { place(); });
            connect(screen, &QScreen::geometryChanged, this, [this] { place(); });
        }
        // QScreen reports the current Wayland transform. Share the orientation
        // interpretation with the lock screen instead of maintaining two maps.
        m_view.rootObject()->setProperty("displayOrientation", int(screen->orientation()));
        const QString side = m_view.rootObject()->property("edge").toString();
        auto edge = LayerShellQt::Window::AnchorTop;
        if (side == QStringLiteral("left")) edge = LayerShellQt::Window::AnchorLeft;
        else if (side == QStringLiteral("right")) edge = LayerShellQt::Window::AnchorRight;
        else if (side == QStringLiteral("bottom")) edge = LayerShellQt::Window::AnchorBottom;
        if (m_layer->anchors() != edge) m_layer->setAnchors(edge);
        m_layer->setMargins(QMargins(4,4,4,4));
        if (side != m_lastSide) {
            m_lastSide = side;
            qInfo() << "Camera cue edge:" << side << "orientation:" << screen->orientation();
        }
        return true;
    }
    void fadeOut() {
        m_timer.stop();
        m_ended = true;
        if (!m_view.isVisible()) return;
        m_view.rootObject()->setProperty("presented", false);
        m_fadeTimer.start(350);
    }
    void hide() {
        m_timer.stop(); m_fadeTimer.stop();
        m_view.rootObject()->setProperty("presented", false);
        QMetaObject::invokeMethod(m_view.rootObject(), "resetVisual");
        m_view.hide();
    }
    bool m_preview = false;
    bool m_locked = true;
    bool m_ended = false;
    bool m_registered = false;
    bool m_registerPending = false;
    unsigned m_retries = 0;
    quint64 m_lockEpoch = 0;
    quint64 m_registrationEpoch = 0;
    qulonglong m_serial = 0;
    QQuickView m_view;
    LayerShellQt::Window *m_layer = nullptr;
    QTimer m_timer, m_fadeTimer, m_registerTimer;
    QPointer<QScreen> m_screen;
    QString m_lastSide;
};

int main(int argc, char **argv) {
    QGuiApplication app(argc, argv);
    app.setApplicationName(QStringLiteral("Surface Gaze Cue"));
    app.setQuitOnLastWindowClosed(false);
    if (app.platformName() != QStringLiteral("wayland")) {
        qCritical() << "Camera cue requires KDE Wayland";
        return 1;
    }
    Cue cue(app.arguments().contains(QStringLiteral("--preview")));
    return app.exec();
}
#include "main.moc"
