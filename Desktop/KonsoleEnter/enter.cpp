// SPDX-License-Identifier: GPL-2.0-or-later
#include "pluginsystem/IKonsolePlugin.h"
#include "MainWindow.h"
#include "session/SessionController.h"
#include <KActionCollection>
#include <KPluginFactory>
#include <KXMLGUIFactory>
#include <QAction>
#include <QCoreApplication>
#include <QIcon>
#include <QKeyEvent>
#include <QPointer>

class SurfaceEnter final : public Konsole::IKonsolePlugin {
    Q_OBJECT
public:
    SurfaceEnter(QObject *parent, const QVariantList &args)
        : IKonsolePlugin(parent, args) {
        setName(QStringLiteral("SurfaceCTL Enter"));
    }
    void createWidgetsForMainWindow(Konsole::MainWindow *) override {}
    void activeViewChanged(Konsole::SessionController *controller, Konsole::MainWindow *window) override {
        if (!window || !controller) return;
        auto *collection = controller->actionCollection();
        const auto name = QStringLiteral("surface-terminal-enter");
        if (collection->action(name)) return;
        auto *action = collection->addAction(name);
        action->setText(QStringLiteral("Enter"));
        action->setIcon(QIcon::fromTheme(QStringLiteral("input-keyboard")));
        action->setToolTip(QStringLiteral("Send Enter to the active terminal"));
        action->setEnabled(!controller->isReadOnly());
        QPointer<Konsole::SessionController> target(controller);
        connect(controller->session(), &Konsole::Session::readOnlyChanged, action, [target, action] {
            action->setEnabled(target && !target->isReadOnly());
        });
        connect(action, &QAction::triggered, this, [target] {
            if (!target || target->isReadOnly() || !target->view()) return;
            auto view = target->view();
            QKeyEvent press(QEvent::KeyPress, Qt::Key_Return, Qt::NoModifier, QStringLiteral("\r"));
            QCoreApplication::sendEvent(view, &press);
            if (view) {
                QKeyEvent release(QEvent::KeyRelease, Qt::Key_Return, Qt::NoModifier, QStringLiteral("\r"));
                QCoreApplication::sendEvent(view, &release);
            }
        });
        // The plugin callback follows the initial XMLGUI merge. Merge this
        // session client again once, with the new action now registered.
        auto *factory = window->guiFactory();
        if (controller->factory() == factory) {
            factory->removeClient(controller);
            factory->addClient(controller);
        }
        qInfo("SurfaceCTL Konsole: Enter registered as session action");
    }
};
K_PLUGIN_CLASS_WITH_JSON(SurfaceEnter, "enter.json")
#include "enter.moc"
