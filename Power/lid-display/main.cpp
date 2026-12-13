#include <QCoreApplication>
#include <QDBusConnection>
#include <QMap>
#include <QProcess>
#include <QDBusInterface>
#include <QDBusReply>
#include <QDBusVariant>
#include <QDebug>
#include <QSocketNotifier>
#include <QTimer>
#include <QVariantMap>
#include <wayland-client.h>
#include "dpms-client.h"
#include "lid-policy.h"
#include <cerrno>
#include <cstring>
#include <memory>
#include <map>
#include <algorithm>
#include <cstdint>
#include <unistd.h>

static constexpr auto loginService = "org.freedesktop.login1";
static constexpr auto loginPath = "/org/freedesktop/login1";
static constexpr auto loginInterface = "org.freedesktop.login1.Manager";

static bool activeLocalWaylandSession() {
    QProcess sessions;
    sessions.start("/usr/bin/loginctl", {"list-sessions", "--no-legend", "--no-pager"});
    if (!sessions.waitForFinished(3000) || sessions.exitCode() != 0)
        return false;
    const QString uid = QString::number(getuid());
    const QStringList rows = QString::fromUtf8(sessions.readAllStandardOutput()).split('\n', Qt::SkipEmptyParts);
    for (const QString &row : rows) {
        const QString id = row.simplified().section(' ', 0, 0);
        if (id.isEmpty())
            continue;
        QProcess query;
        query.start("/usr/bin/loginctl", {"show-session", id, "--property=User",
                    "--property=Seat", "--property=Type", "--property=Active",
                    "--property=Remote"});
        if (!query.waitForFinished(3000) || query.exitCode() != 0)
            continue;
        QMap<QString, QString> properties;
        const QStringList values = QString::fromUtf8(query.readAllStandardOutput()).split('\n', Qt::SkipEmptyParts);
        for (const QString &value : values)
            properties.insert(value.section('=', 0, 0), value.section('=', 1));
        if (properties.value("User") == uid && properties.value("Seat") == "seat0"
            && properties.value("Type") == "wayland" && properties.value("Active") == "yes"
            && properties.value("Remote") == "no")
            return true;
    }
    return false;
}

class Guard : public QObject {
    Q_OBJECT
    struct Output {
        Guard *guard;
        wl_output *object = nullptr;
        org_kde_kwin_dpms *dpms = nullptr;
        QString name;
        bool supported = false;
        bool known = false;
        bool on = true;
        LidPolicy policy;
        unsigned retries = 0;
    };
public:
    explicit Guard(bool dryRun): dry(dryRun) {
        display = wl_display_connect(nullptr);
        if (!display) qFatal("Cannot connect to Wayland");
        registry = wl_display_get_registry(display);
        static const wl_registry_listener regListener = {global, removed};
        wl_registry_add_listener(registry, &regListener, this);
        if (wl_display_roundtrip(display) < 0 || wl_display_roundtrip(display) < 0)
            qFatal("Wayland discovery failed");
        if (!manager) qFatal("KWin DPMS protocol unavailable");
        for (auto &[id,o]: outputs) attach(*o);
        if (wl_display_roundtrip(display) < 0) qFatal("DPMS discovery failed");
        reader = new QSocketNotifier(wl_display_get_fd(display), QSocketNotifier::Read, this);
        writer = new QSocketNotifier(wl_display_get_fd(display), QSocketNotifier::Write, this);
        writer->setEnabled(false);
        connect(reader,&QSocketNotifier::activated,this,[this]{
            if (wl_display_dispatch(display) < 0) { qCritical()<<"Wayland disconnected"; QCoreApplication::exit(1); return; }
            flush();
        });
        connect(writer,&QSocketNotifier::activated,this,[this]{flush();});
        timer.setSingleShot(true);
        connect(&timer,&QTimer::timeout,this,&Guard::enforce);
        auto bus = QDBusConnection::systemBus();
        if (!bus.connect(loginService,loginPath,"org.freedesktop.DBus.Properties","PropertiesChanged",
                         this,SLOT(changed(QString,QVariantMap,QStringList))) ||
            !bus.connect(loginService,loginPath,loginInterface,"PrepareForSleep",this,SLOT(sleep(bool))))
            qFatal("Cannot subscribe to lid and sleep events");
        // Subscribe first, then sample the current lid. No input grabbing or polling.
        readLid();
        qInfo()<<"Lid display guard ready; internal eDP-1 only; dry-run:"<<dry;
        schedule();
        if (dry) QTimer::singleShot(4000,qApp,&QCoreApplication::quit);
    }
    ~Guard() override {
        for(auto &[id,o]: outputs) destroy(*o);
        if(manager) org_kde_kwin_dpms_manager_destroy(manager);
        if(registry) wl_registry_destroy(registry);
        if(display) wl_display_disconnect(display);
    }
private Q_SLOTS:
    void changed(const QString &iface,const QVariantMap &values,const QStringList &invalidated) {
        if(iface!=loginInterface) return;
        if(values.contains("LidClosed")) updateLid(values.value("LidClosed").toBool());
        else if(invalidated.contains("LidClosed")) readLid();
    }
    void sleep(bool preparing) {
        sleeping=preparing;
        timer.stop();
        for(auto &[id,o]: outputs) o->policy.sleeping=sleeping;
        if(!sleeping) readLid();
    }
private:
    void readLid() {
        QDBusInterface props(loginService,loginPath,"org.freedesktop.DBus.Properties",QDBusConnection::systemBus());
        props.setTimeout(1500);
        QDBusReply<QDBusVariant> r=props.call("Get",loginInterface,"LidClosed");
        if(!r.isValid() || r.value().variant().metaType().id()!=QMetaType::Bool) {
            closed.reset();
            for(auto &[id,o]:outputs) o->policy.closed.reset();
            qWarning()<<"Unknown lid state; no display action";
            return;
        }
        updateLid(r.value().variant().toBool());
    }
    void updateLid(bool value) {
        bool transition=!closed.has_value() || *closed!=value;
        closed=value;
        for(auto &[id,o]:outputs) {
            o->policy.closed=closed;
            o->policy.sleeping=sleeping;
            if(transition) o->retries=0;
        }
        if(transition) qInfo()<<"Lid"<<(value?"closed":"open");
        schedule();
    }
    void schedule(int ms=180) {
        if(!closed.has_value() || sleeping || !reader) return;
        if(!timer.isActive()) timer.start(ms);
    }
    void enforce() {
        if(sleeping || !closed.has_value() || !activeLocalWaylandSession()) return;
        // Never set the panel when detached and the physical lid isn't closed.
        for(auto &[id,o]:outputs) {
            if(o->name!="eDP-1" || !o->dpms || !o->known || !o->supported) continue;
            // Do not repeatedly hammer a compositor that refuses a request.
            if(*closed && o->on && o->retries>=3) continue;
            auto action=o->policy.decide(o->supported,o->on);
            if(action==LidPolicy::Action::None) continue;
            bool off=action==LidPolicy::Action::Off;
            qInfo()<<"Internal panel"<<(off?"off":"on")<<"requested"<<(dry?"(dry-run)":"");
            if(dry) continue;
            if(off) ++o->retries;
            org_kde_kwin_dpms_set(o->dpms,off?ORG_KDE_KWIN_DPMS_MODE_OFF:ORG_KDE_KWIN_DPMS_MODE_ON);
            // Bound retries if no mode acknowledgement comes back.
            if(off) schedule(700);
        }
        flush();
    }
    void flush() {
        if(wl_display_flush(display)<0) {
            if(errno==EAGAIN) writer->setEnabled(true);
            else {qCritical()<<"Wayland write failed";QCoreApplication::exit(1);}
        } else if(writer) writer->setEnabled(false);
    }
    static void global(void *data,wl_registry *reg,uint32_t id,const char *interface,uint32_t version) {
        auto g=static_cast<Guard*>(data);
        if(!strcmp(interface,org_kde_kwin_dpms_manager_interface.name)) {
            g->manager=static_cast<org_kde_kwin_dpms_manager*>(wl_registry_bind(reg,id,&org_kde_kwin_dpms_manager_interface,1));
            for(auto &[key,o]:g->outputs) g->attach(*o);
        } else if(!strcmp(interface,wl_output_interface.name) && version>=4) {
            auto o=std::make_unique<Output>(); o->guard=g;
            o->policy.closed=g->closed; o->policy.sleeping=g->sleeping;
            o->object=static_cast<wl_output*>(wl_registry_bind(reg,id,&wl_output_interface,4));
            static const wl_output_listener listener={geometry,mode,outputDone,scale,name,description};
            wl_output_add_listener(o->object,&listener,o.get());
            g->outputs.emplace(id,std::move(o));
        }
    }
    static void removed(void *data,wl_registry *,uint32_t id) {
        auto g=static_cast<Guard*>(data);
        auto it=g->outputs.find(id);
        if(it!=g->outputs.end()) {g->destroy(*it->second);g->outputs.erase(it);}
    }
    static void geometry(void*,wl_output*,int32_t,int32_t,int32_t,int32_t,int32_t,const char*,const char*,int32_t){}
    static void mode(void*,wl_output*,uint32_t,int32_t,int32_t,int32_t){}
    static void scale(void*,wl_output*,int32_t){}
    static void description(void*,wl_output*,const char*){}
    static void name(void *data,wl_output*,const char *n) {static_cast<Output*>(data)->name=QString::fromUtf8(n);}
    static void outputDone(void *data,wl_output*) {auto o=static_cast<Output*>(data);o->guard->attach(*o);}
    void attach(Output &o) {
        if(!manager || o.dpms || o.name!="eDP-1") return;
        o.dpms=org_kde_kwin_dpms_manager_get(manager,o.object);
        static const org_kde_kwin_dpms_listener listener={supported,dpmsMode,dpmsDone};
        org_kde_kwin_dpms_add_listener(o.dpms,&listener,&o);
    }
    static void supported(void *data,org_kde_kwin_dpms*,uint32_t value){static_cast<Output*>(data)->supported=value!=0;}
    static void dpmsMode(void *data,org_kde_kwin_dpms*,uint32_t value) {
        auto o=static_cast<Output*>(data);
        bool on=value==ORG_KDE_KWIN_DPMS_MODE_ON;
        if(!o->known || o->on!=on) {
            o->retries=0;
            qInfo()<<"Internal panel DPMS"<<(on?"on":"off");
        }
        o->known=true;o->on=on;
    }
    static void dpmsDone(void *data,org_kde_kwin_dpms*) {
        auto o=static_cast<Output*>(data);
        o->guard->schedule();
    }
    void destroy(Output &o) {
        if(o.dpms)org_kde_kwin_dpms_release(o.dpms);
        if(o.object)wl_output_release(o.object);
    }
    bool dry=false,sleeping=false;
    std::optional<bool> closed;
    wl_display *display=nullptr;
    wl_registry *registry=nullptr;
    org_kde_kwin_dpms_manager *manager=nullptr;
    QSocketNotifier *reader=nullptr,*writer=nullptr;
    QTimer timer;
    std::map<uint32_t,std::unique_ptr<Output>> outputs;
};
int main(int argc,char **argv){
    QCoreApplication app(argc,argv);
    Guard guard(app.arguments().contains("--dry-run"));
    return app.exec();
}
#include "main.moc"
