from pathlib import Path
import os
import re
data_home=Path(os.environ.get("XDG_DATA_HOME",str(Path.home()/".local/share")))
p=data_home/"applications"/"waydroid.org.jw.jwlibrary.mobile.desktop"
if p.exists():
    s=p.read_text()
    t=re.sub(r'^Exec=waydroid app launch org\.jw\.jwlibrary\.mobile$', 'Exec=/usr/bin/jw-library', s, flags=re.M)
    t=t.replace('Categories=X-WayDroid-App;', 'Categories=Education;X-WayDroid-App;')
    if t!=s:
        p.write_text(t)
