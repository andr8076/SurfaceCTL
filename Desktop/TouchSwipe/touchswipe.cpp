// SPDX-License-Identifier: GPL-2.0-or-later
#include "effect/effect.h"
#include "effect/effecthandler.h"
#include "core/output.h"
#include "input.h"
#include "input_event.h"
#include "touch_input.h"
#include "virtualdesktops.h"
#include "workspace.h"
#include "tabbox/tabbox.h"
#include <QElapsedTimer>
#include <QHash>
#include <QPointer>
#include <QTimer>
#include <QDebug>
#include <algorithm>
#include <cmath>

namespace KWin {
class SurfaceTouchFilter final : public InputEventFilter {
public:
    SurfaceTouchFilter() : InputEventFilter(InputFilterOrder::ScreenEdge) {
        m_threeTimer.setSingleShot(true);
        m_threeTimer.setInterval(180);
        QObject::connect(&m_threeTimer, &QTimer::timeout, &m_threeTimer, [this] {
            if (m_owned && m_fingers == 3 && !m_released && m_points.size() == 3) {
                if (openSwitcher()) updateSwitcher();
            }
        });
        if (auto *tab = workspace()->tabbox()) {
            QObject::connect(tab, &TabBox::TabBox::tabBoxClosed, &m_threeTimer, [this] {
                if (m_tabOpen) { m_tabOpen = false; m_released = true; }
            });
        }
    }
    void install() { input()->installInputEventFilter(this); }
    bool touchDown(TouchDownEvent *e) override {
        if (m_forwardCancel || effects->isScreenLocked()) return false;
        const int physical = input()->touch()->touchPointCount();
        if (m_owned) {
            if (m_fingers == 3 && physical == 4 && !m_released &&
                e->time - m_firstTime <= std::chrono::milliseconds(400)) {
                m_threeTimer.stop();
                closeSwitcher(false);
                m_points.insert(e->id, e->pos);
                m_fingers = 4;
                m_start = center();
                m_output = workspace()->outputAt(m_start);
                auto *manager = VirtualDesktopManager::self();
                m_desktop = manager && m_output ? manager->currentDesktop(m_output) : nullptr;
                m_moving = false;
                m_offset = 0;
                if (!manager || manager->grid().width() < 2 || !m_desktop) finish(false);
            } else if (physical > m_fingers) {
                finish(false);
            }
            return true;
        }
        // InputActions can replay events without updating KWin's physical count.
        if (physical == 1 && !m_points.contains(e->id)) {
            m_points.clear();
            m_firstTime = e->time;
        }
        if (!m_points.contains(e->id)) {
            m_points.insert(e->id, e->pos);
            if (m_points.size() == 1) m_firstTime = e->time;
        }
        auto *manager = VirtualDesktopManager::self();
        if ((physical != 3 && physical != 4) || m_points.size() != physical ||
            e->time - m_firstTime > std::chrono::milliseconds(400) || !manager) return false;
        auto *full = effects->activeFullScreenEffect();
        if (full && !QString::fromLatin1(full->metaObject()->className()).endsWith(QStringLiteral("SmoothSwipeEffect"))
                 && !QString::fromLatin1(full->metaObject()->className()).endsWith(QStringLiteral("SlideEffect"))) return false;
        auto *tab = workspace()->tabbox();
        if (physical == 3 && (!tab || tab->isGrabbed() || tab->isDisplayed())) return false;
        if (physical == 4 && manager->grid().width() < 2) return false;
        m_start = center();
        m_output = workspace()->outputAt(m_start);
        if (!m_output || m_output->geometry().width() <= 0) return false;
        m_desktop = manager->currentDesktop(m_output);
        if (!m_desktop) return false;
        m_owned = true;
        m_released = false;
        m_moving = false;
        m_offset = 0;
        m_fingers = physical;
        m_stepAnchor = m_start.x();
        m_steps = 0;
        m_repeat = false;
        m_threeElapsed.restart();
        // Cancel downstream gesture recognizers, without clearing the physical
        // touch slots in TouchInputRedirection. Suppress every remaining lift.
        m_forwardCancel = true;
        // Deliver the extra contact to the downstream recognizer first:
        // the built-in three-contact shortcut cancels when a fourth arrives.
        if (m_fingers == 4) input()->processFilters(&InputEventFilter::touchDown, e);
        input()->processFilters(&InputEventFilter::touchCancel);
        m_forwardCancel = false;
        if (m_fingers == 3) m_threeTimer.start();
        return true;
    }
    bool touchMotion(TouchMotionEvent *e) override {
        if (m_forwardCancel) return false;
        if (m_points.contains(e->id)) m_points[e->id] = e->pos;
        if (!m_owned) return false;
        if (m_released || effects->isScreenLocked() || !m_output || !m_desktop) return true;
        return true;
    }
    bool touchFrame() override {
        if (m_forwardCancel) return false;
        if (!m_owned) return false;
        if (m_fingers == 3) {
            if (!m_released && m_points.size() == 3 && !effects->isScreenLocked()) {
                const QPointF delta = center() - m_start;
                if (!m_steps && std::abs(delta.y()) > 30 && std::abs(delta.y()) > std::abs(delta.x()) * 1.4) {
                    finish(false);
                } else if (m_tabOpen) {
                    updateSwitcher();
                }
            }
            return true;
        }
        if (!m_released && m_points.size() == 4 && m_output && m_desktop && !effects->isScreenLocked()) {
            const QPointF delta = center() - m_start;
            if (!m_moving) {
                if (std::abs(delta.y()) > 22 && std::abs(delta.y()) > std::abs(delta.x())) {
                    finish(false);
                    return true;
                }
                if (std::abs(delta.x()) < 12 || std::abs(delta.x()) < std::abs(delta.y()) * 1.25) return true;
                m_moving = true;
            }
            update(-delta.x() / (m_output->geometry().width() * 0.8));
        }
        return true;
    }
    bool touchUp(TouchUpEvent *e) override {
        if (m_forwardCancel) return false;
        const int physical = input()->touch()->touchPointCount();
        if (m_owned) {
            // The first physical lift settles the desktop. Later lifts are
            // swallowed, so none can be interpreted as a fresh long press.
            if (!m_forwardCancel && physical < m_points.size()) {
                finish(true);
                m_points.remove(e->id);
            }
            if (physical == 0) {
                const int step = m_pendingStep;
                reset();
                if (step) QTimer::singleShot(0, &m_threeTimer, [this, step] {
                    if (m_owned || effects->isScreenLocked() || effects->hasActiveFullScreenEffect()) return;
                    if (auto *tab = workspace()->tabbox(); tab && !tab->isGrabbed()) {
                        if (step > 0) tab->slotWalkThroughWindows();
                        else tab->slotWalkBackThroughWindows();
                    }
                });
            }
            return true;
        }
        // Ignore synthetic lifts emitted by InputActions.
        if (physical < m_points.size()) m_points.remove(e->id);
        if (physical == 0) m_points.clear();
        return false;
    }
    bool touchCancel() override {
        if (m_forwardCancel) return false;
        if (input()->touch()->touchPointCount() != 0 && !m_owned) return false;
        const bool consumed = m_owned;
        finish(false);
        reset();
        return consumed;
    }
    void abort() { finish(false); reset(); }
private:
    QPointF center() const {
        QPointF p;
        for (auto v : m_points) p += v;
        return m_points.isEmpty() ? p : p / m_points.size();
    }
    bool openSwitcher() {
        if (m_tabOpen) return true;
        if (effects->isScreenLocked() || effects->hasActiveFullScreenEffect()) return false;
        auto *tab = workspace()->tabbox();
        if (!tab || tab->isGrabbed() || tab->isDisplayed()) return false;
        // The native border toggle starts the standard switcher in a mode
        // that does not require holding a physical keyboard modifier.
        m_tabOpen = tab->toggle(ElectricNone);
        return m_tabOpen;
    }
    void closeSwitcher(bool commit) {
        if (!m_tabOpen) return;
        m_tabOpen = false;
        auto *tab = workspace()->tabbox();
        if (!tab || !tab->isGrabbed()) return;
        if (commit && m_steps != 0 && !effects->isScreenLocked()) tab->accept();
        else tab->close(true);
    }
    void updateSwitcher(bool final = false) {
        if (!m_tabOpen || m_points.size() != 3) return;
        auto *tab = workspace()->tabbox();
        if (!tab || !tab->isGrabbed() || !tab->isDisplayed()) return;
        const qreal x = center().x();
        const qreal dx = x - m_start.x();
        const qreal dy = center().y() - m_start.y();
        if (!m_steps && !m_repeat) {
            if (std::abs(dx) < 24 || std::abs(dx) < std::abs(dy) * 1.25) return;
            tab->nextPrev(dx > 0);
            m_steps = dx > 0 ? 1 : -1;
            m_stepAnchor = x;
            return;
        }
        // A quick swipe is always one Alt+Tab. Longer drags enter
        // repeated navigation and use distance, not time, to advance.
        if (!m_repeat) {
            if (m_threeElapsed.elapsed() < 320 || final) {
                // A short swipe can return through neutral or reverse.
                if (m_steps > 0 && dx < -24) { tab->nextPrev(false); tab->nextPrev(false); m_steps = -1; }
                else if (m_steps < 0 && dx > 24) { tab->nextPrev(true); tab->nextPrev(true); m_steps = 1; }
                return;
            }
            m_repeat = true;
        }
        constexpr qreal step = 100;
        qreal travel = x - m_stepAnchor;
        int n = 0;
        while (std::abs(travel) >= step && n++ < 12) {
            const bool forward = travel > 0;
            tab->nextPrev(forward);
            m_steps += forward ? 1 : -1;
            m_stepAnchor += forward ? step : -step;
            travel = x - m_stepAnchor;
        }
    }
    void update(qreal offset) {
        auto *manager = VirtualDesktopManager::self();
        if (!manager || !m_output || !m_desktop || manager->currentDesktop(m_output) != m_desktop) {
            finish(false);
            return;
        }
        m_offset = std::clamp(offset, -1.0, 1.0);
        const bool wrap = manager->isNavigationWrappingAround();
        auto *target = m_offset < 0 ? manager->toLeft(m_desktop, wrap) : manager->toRight(m_desktop, wrap);
        if (target == m_desktop) m_offset = 0;
        const auto outputs = manager->isPerOutputVirtualDesktops() ? QList<LogicalOutput *>{m_output.data()} : workspace()->outputs();
        for (auto *output : outputs) Q_EMIT manager->currentChanging(manager->currentDesktop(output), QPointF(m_offset, 0), output);
    }
    void finish(bool commit) {
        if (!m_owned || m_released) return;
        m_released = true;
        if (m_fingers == 3) {
            m_threeTimer.stop();
            if (commit && !effects->isScreenLocked() && m_points.size() == 3) {
                const QPointF delta = center() - m_start;
                if (!m_tabOpen && std::abs(delta.x()) >= 24 && std::abs(delta.x()) >= std::abs(delta.y()) * 1.25) {
                    // A gesture completed before the menu opens is exactly
                    // the native one-step Alt+Tab action (no keyboard synthesis).
                    m_pendingStep = delta.x() > 0 ? 1 : -1;
                } else {
                    updateSwitcher(true);
                }
            }
            closeSwitcher(commit);
            return;
        }
        auto *manager = VirtualDesktopManager::self();
        if (!manager || !m_moving) return;
        if (commit && m_output && m_desktop && !effects->isScreenLocked() &&
            manager->currentDesktop(m_output) == m_desktop && std::abs(m_offset) >= 0.25) {
            auto *target = m_offset < 0 ? manager->toLeft(m_desktop, manager->isNavigationWrappingAround())
                                       : manager->toRight(m_desktop, manager->isNavigationWrappingAround());
            if (target != m_desktop && manager->setCurrent(target, m_output)) return;
        }
        Q_EMIT manager->currentChangingCancelled();
    }
    void reset() {
        m_threeTimer.stop();
        m_fingers = 0;
        m_steps = 0;
        m_pendingStep = 0;
        m_repeat = false;
        m_tabOpen = false;
        m_points.clear();
        m_owned = m_released = m_moving = false;
        m_output.clear();
        m_desktop.clear();
        m_offset = 0;
    }
    QHash<qint32, QPointF> m_points;
    QPointF m_start;
    std::chrono::microseconds m_firstTime{};
    QPointer<LogicalOutput> m_output;
    QPointer<VirtualDesktop> m_desktop;
    QTimer m_threeTimer;
    QElapsedTimer m_threeElapsed;
    qreal m_stepAnchor = 0;
    int m_fingers = 0, m_steps = 0, m_pendingStep = 0;
    bool m_tabOpen = false, m_repeat = false;
    qreal m_offset = 0;
    bool m_owned = false, m_released = false, m_moving = false, m_forwardCancel = false;
};

class SurfaceTouchSwipe final : public Effect {
    Q_OBJECT
public:
    SurfaceTouchSwipe() {
        // Install after other effects are created, ahead of the InputActions
        // filter at the same ScreenEdge priority. Lock screen remains earlier.
        QTimer::singleShot(0, this, [this] {
            m_filter = std::make_unique<SurfaceTouchFilter>();
            m_filter->install();
        });
        QTimer::singleShot(1000, this, &SurfaceTouchSwipe::reorderFilter);
        connect(effects, &EffectsHandler::screenAboutToLock, this, [this] {
            if (m_filter) m_filter->abort();
        });
#ifdef SURFACE_TEST
        auto origin = std::make_shared<QElapsedTimer>();
        origin->start();
        auto stamp = [origin] { return std::chrono::microseconds(1000000 + origin->elapsed() * 1000); };
        auto down = [stamp](int count) {
            for (int i=0;i<count;i++) input()->touch()->processDown(i,QPointF(480,240+i*25),stamp());
        };
        auto move = [this,stamp](int count,int x) {
            for (int i=0;i<count;i++) input()->touch()->processMotion(i,QPointF(x,240+i*25),stamp());
            m_filter->touchFrame();
        };
        auto up = [stamp](int count) {
            for (int i=0;i<count;i++) input()->touch()->processUp(i,stamp());
        };
        auto previous = std::make_shared<Window *>(nullptr);
        QTimer::singleShot(2400,this,[down,previous] {
            *previous = workspace()->activeWindow();
            down(3);
        });
        QTimer::singleShot(2650,this,[move,up,previous] {
            auto *tab=workspace()->tabbox();
            auto list=tab->currentClientList();
            auto initial=tab->currentClient();
            qInfo("SURFACE_TEST three-hold open=%d count=%lld initialActive=%d",tab->isDisplayed(),(long long)list.size(),initial==*previous);
            move(3,790);
            auto chosen=tab->currentClient();
            int i=list.indexOf(initial);
            qInfo("SURFACE_TEST forward one=%d",list.size()>1 && i>=0 && chosen==list.at((i+1)%list.size()));
            up(3);
            qInfo("SURFACE_TEST forward accepted=%d closed=%d",workspace()->activeWindow()==chosen,!tab->isGrabbed());
        });
        QTimer::singleShot(3100,this,[down,move,up] {
            auto *before=workspace()->activeWindow();
            down(3);
            move(3,200);
            up(3);
            QTimer::singleShot(200,[before] {
                auto *tab=workspace()->tabbox();
                auto list=tab->currentClientList();
                int i=list.indexOf(before);
                auto *expected=i>=0 && list.size()>1 ? list.at((i+list.size()-1)%list.size()) : nullptr;
                qInfo("SURFACE_TEST reverse selected=%d changed=%d accepted=%d closed=%d contacts=%d",
                    expected && tab->currentClient()==expected,workspace()->activeWindow()!=before,
                    expected && workspace()->activeWindow()==expected,!tab->isGrabbed(),input()->touch()->touchPointCount());
            });
        });
        QTimer::singleShot(3600,this,[down] { down(3); });
        QTimer::singleShot(3900,this,[move] { move(3,530); });
        QTimer::singleShot(4100,this,[move] { move(3,530); });
        QTimer::singleShot(4250,this,[move,up] {
            auto *tab=workspace()->tabbox();
            auto list=tab->currentClientList();
            auto *before=tab->currentClient();
            move(3,760);
            int i=list.indexOf(before);
            qInfo("SURFACE_TEST long drag two=%d",list.size()>2 && i>=0 && tab->currentClient()==list.at((i+2)%list.size()));
            up(3);
        });
        QTimer::singleShot(4700,this,[down,move,up] {
            auto *manager=VirtualDesktopManager::self();
            auto before=manager->current();
            down(4);
            move(4,110);
            up(4);
            qInfo("SURFACE_TEST four-finger workspace before=%u after=%u contacts=%d switcherClosed=%d",before,manager->current(),input()->touch()->touchPointCount(),!workspace()->tabbox()->isGrabbed());
        });
#endif
    }
    ~SurfaceTouchSwipe() override { if (m_filter) m_filter->abort(); }
    bool isActive() const override { return false; }
private Q_SLOTS:
    void reorderFilter() {
        QTimer::singleShot(0, this, [this] {
            if (m_filter && input()->touch()->touchPointCount() == 0) {
                input()->uninstallInputEventFilter(m_filter.get());
                m_filter->install();
            }
        });
    }
private:
    std::unique_ptr<SurfaceTouchFilter> m_filter;
};
KWIN_EFFECT_FACTORY(SurfaceTouchSwipe, "metadata.json")
}
#include "touchswipe.moc"
