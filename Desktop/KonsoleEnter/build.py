from pathlib import Path
import subprocess, shlex, sys
base=Path(sys.argv[1])
project=Path(__file__).resolve().parent
commands=subprocess.check_output(['ninja','-C',str(base/'build'),'-t','commands','konsole_quickcommandsplugin'],text=True)
line=next(x for x in commands.splitlines() if 'quickcommandsplugin.cpp.o -c' in x)
args=shlex.split(line)
flags=args[1:args.index('-MD')]
flags=[x for x in flags if not x.startswith('-DKPLUGINFACTORY_PLUGIN_CLASS_INTERNAL_NAME=') and x!='-Dkonsole_quickcommandsplugin_EXPORTS']
flags+=['-DKPLUGINFACTORY_PLUGIN_CLASS_INTERNAL_NAME=surfacectl_konsole_enter_factory','-I'+str(project)]
mocflags=[]; i=0
while i<len(flags):
    x=flags[i]
    if x=='-isystem':
        mocflags+=['-I'+flags[i+1]]; i+=2; continue
    if x.startswith(('-I','-D')): mocflags.append(x)
    i+=1
subprocess.run(['/usr/lib/qt6/moc',*mocflags,str(project/'enter.cpp'),'-o',str(project/'enter.moc')],check=True)
libs=['/usr/lib/libkonsoleapp.so.26.08.3','/usr/lib/libkonsoleprivate.so.26.08.3','-lKF6XmlGui','-lKF6CoreAddons','-lQt6Widgets','-lQt6Gui','-lQt6Core']
subprocess.run(['/usr/bin/c++',*flags,'-shared','-Wl,-z,defs',str(project/'enter.cpp'),*libs,'-o',str(project/'surfacectl_konsole_enter.so')],check=True)
