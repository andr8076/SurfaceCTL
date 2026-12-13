import dbus, dbus.service, dbus.lowlevel
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
DBusGMainLoop(set_as_default=True)
bus=dbus.SystemBus()
name=dbus.service.BusName('com.gundulabs.Gaze', bus=bus, do_not_queue=True)
class Mock(dbus.service.Object):
    @dbus.service.method('com.gundulabs.Gaze', in_signature='', out_signature='', sender_keyword='sender')
    def RegisterDesktopCue(self, sender=None):
        if getattr(self, 'registered', False): return
        self.registered=True
        print('registered directed listener', flush=True)
        for delay,serial,phase in [(150,1,'searching'),(600,1,'analyzing'),(1000,1,'finished'),(1600,2,'searching'),(2100,2,'position'),(2500,2,'matched')]:
            def emit(serial=serial, phase=phase):
                msg=dbus.lowlevel.SignalMessage('/com/gundulabs/Gaze','com.gundulabs.Gaze','DesktopScanState')
                msg.set_destination(sender)
                msg.append(dbus.UInt64(serial),phase,signature='ts')
                bus.send_message(msg)
                return False
            GLib.timeout_add(delay,emit)
mock=Mock(name,'/com/gundulabs/Gaze')
screen_name=dbus.service.BusName('org.freedesktop.ScreenSaver',bus=bus,do_not_queue=True)
class TestScreenSaver(dbus.service.Object):
    @dbus.service.method('org.freedesktop.ScreenSaver',in_signature='',out_signature='b')
    def GetActive(self):
        return False
screen=TestScreenSaver(screen_name,'/ScreenSaver')
loop=GLib.MainLoop()
GLib.timeout_add(6000,lambda: (loop.quit(),False)[1])
loop.run()
