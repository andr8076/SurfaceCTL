// SPDX-License-Identifier: GPL-2.0-or-later
#include "effect/effect.h"
#include "effect/effecthandler.h"
#include "input.h"
#include "input_event.h"
#include "main.h"
#include "tabletmodemanager.h"
#include "window.h"
#include "workspace.h"
#include <QDBusConnection>
#include <QPointer>
#include <QDebug>
#include <memory>

namespace KWin {
static Window *laptopMove()
{
    if (!input() || !workspace() || !effects || effects->isScreenLocked())
        return nullptr;
    auto *tablet = kwinApp()->tabletModeManager();
    if (!tablet || tablet->effectiveTabletMode())
        return nullptr;
    auto *w = workspace()->moveResizeWindow();
    return w && w->isInteractiveMove() ? w : nullptr;
}

class HoldFilter final : public InputEventFilter
{
public:
    HoldFilter() : InputEventFilter(InputFilterOrder::Effects) {}
    void install() { input()->installInputEventFilter(this); }
    bool pointerButton(PointerButtonEvent *event) override
    {
        auto *w = laptopMove();
        if (!w || (m_armed && m_armed != w)) {
            m_armed.clear();
            return false;
        }
        if (event->button == Qt::RightButton &&
            event->state == PointerButtonState::Released) {
            m_armed.clear();
            return false;
        }
        if (event->button == Qt::LeftButton &&
            event->state == PointerButtonState::Released &&
            m_armed == w &&
            event->buttons.testFlag(Qt::RightButton) &&
            !event->buttons.testFlag(Qt::LeftButton)) {
            m_armed.clear();
            w->endInteractiveMoveResize();
            return true;
        }
        return false;
    }

    QString revealState()
    {
        auto *w = laptopMove();
        if (!w) {
            m_armed.clear();
            return {};
        }
        const auto buttons = input()->qtButtonStates();
        const bool right = buttons.testFlag(Qt::RightButton) &&
                           buttons.testFlag(Qt::LeftButton);
        m_armed = right ? w : nullptr;
        QStringList states;
        if (input()->keyboardModifiers().testFlag(Qt::AltModifier))
            states << QStringLiteral("AltModifier");
        if (right)
            states << QStringLiteral("RightButton");
        return states.join(QLatin1Char(' '));
    }

private:
    QPointer<Window> m_armed;
};

class SurfaceMouseTilerHold final : public Effect
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.surfacectl.MouseTilerHold")
public:
    SurfaceMouseTilerHold()
    {
        m_registered = QDBusConnection::sessionBus().registerObject(
            QStringLiteral("/SurfaceCTL/MouseTilerHold"), this,
            QDBusConnection::ExportScriptableSlots);
        if (m_registered) {
            m_filter = std::make_unique<HoldFilter>();
            m_filter->install();
            qInfo("SurfaceCTL Mouse Tiler: native hold handler registered");
        } else {
            qWarning("SurfaceCTL Mouse Tiler: could not register hold handler");
        }
    }

    ~SurfaceMouseTilerHold() override
    {
        m_filter.reset();
        if (m_registered)
            QDBusConnection::sessionBus().unregisterObject(
                QStringLiteral("/SurfaceCTL/MouseTilerHold"));
    }

    bool isActive() const override { return false; }

public Q_SLOTS:
    Q_SCRIPTABLE QString revealState()
    {
        return m_filter ? m_filter->revealState() : QString();
    }

private:
    bool m_registered = false;
    std::unique_ptr<HoldFilter> m_filter;
};

KWIN_EFFECT_FACTORY(SurfaceMouseTilerHold, "metadata.json")
}
#include "mousetilerhold.moc"
