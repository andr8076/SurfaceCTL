#!/usr/bin/python3
"""Unprivileged isolated build entry point. Never run as root."""
import os,pathlib,re,subprocess,sys
def declared_keys(srcinfo):
    keys=set()
    for line in srcinfo.splitlines():
        field, sep, value=line.strip().partition(" = ")
        if field!="validpgpkeys" or not sep:continue
        fingerprint=value.strip().upper()
        if not re.fullmatch(r"[A-F0-9]{40}|[A-F0-9]{64}",fingerprint):
            raise RuntimeError("Invalid declared PGP fingerprint")
        keys.add(fingerprint)
    if len(keys)>20:raise RuntimeError("Too many declared PGP keys")
    return sorted(keys)

def fetch_keys(src,env):
    # Only the full fingerprints declared in AUR metadata; never disable verification.
    info=src/".SRCINFO"
    if not info.is_file():raise RuntimeError("AUR .SRCINFO missing")
    if info.stat().st_size>1024*1024:raise RuntimeError("AUR metadata too large")
    keys=declared_keys(info.read_text())
    if not keys:return
    gpg=["/usr/bin/gpg","--batch","--no-tty"]
    for key in keys:
        for server in ("hkps://keys.openpgp.org","hkps://keyserver.ubuntu.com"):
            try:
                subprocess.run(gpg+["--keyserver",server,"--recv-keys",key],
                               env=env,stdin=subprocess.DEVNULL,check=True,timeout=45)
                p=subprocess.run(gpg+["--with-colons","--fingerprint","--list-keys",key],
                                 env=env,stdin=subprocess.DEVNULL,capture_output=True,text=True,check=True,timeout=10)
                if key in [line.split(":")[9].upper() for line in p.stdout.splitlines()
                           if line.startswith("fpr:") and len(line.split(":"))>9]:
                    break
            except (subprocess.SubprocessError,OSError):
                pass
        else:raise RuntimeError("Could not retrieve declared signing key "+key)

def main():
    if os.geteuid()==0 or len(sys.argv)!=3:raise SystemExit("Unprivileged builder required")
    base,work=sys.argv[1:]
    if base!="--self-test" and (not re.fullmatch(r"[a-zA-Z0-9@._+][a-zA-Z0-9@._+-]{0,127}",base) or base in (".","..")):
        raise SystemExit("Invalid package base")
    w=pathlib.Path(work)
    if w.resolve()!=pathlib.Path.cwd() or os.environ.get("HOME")!=str(w):raise SystemExit("Invalid build workspace")
    dest=w/"packages";dest.mkdir(mode=0o700)
    gnupg=w/".gnupg";gnupg.mkdir(mode=0o700)
    env={"PATH":"/usr/bin","HOME":str(w),"LC_ALL":"C.UTF-8","PKGDEST":str(dest),"GIT_CONFIG_NOSYSTEM":"1","GNUPGHOME":str(gnupg)}
    if base=="--self-test":
        if os.geteuid() == 0:
            raise RuntimeError("Build identity is root")
        try:
            homes = list(pathlib.Path("/home").iterdir())
        except OSError:
            homes = []
        if any(os.access(home, os.R_OK | os.X_OK) for home in homes):
            raise RuntimeError("Build identity can inspect a user home directory")
        status=pathlib.Path("/proc/self/status").read_text()
        if not re.search(r"^NoNewPrivs:\s+1$",status,re.M):
            raise RuntimeError("NoNewPrivileges not active")
        (w/"src").mkdir(mode=0o700)
        (w/"src"/"PKGBUILD").write_text("""pkgname=surfacectl-aur-test-fixture
pkgver=1.0
pkgrel=1
pkgdesc='Temporary local packaging fixture; never installed'
arch=('any')
license=('MIT')
package() {
    install -d "$pkgdir/usr/share/surfacectl-aur-test-fixture"
    printf 'Test only\\n' > "$pkgdir/usr/share/surfacectl-aur-test-fixture/test.txt"
}
""")
    else:
        subprocess.run(["/usr/bin/git","-c","core.hooksPath=/dev/null","clone","--depth","1","--","https://aur.archlinux.org/"+base+".git",str(w/"src")],
                       env=env,stdin=subprocess.DEVNULL,check=True)
        fetch_keys(w/"src",env)
    subprocess.run(["/usr/bin/makepkg","--config","/etc/makepkg.conf","--noconfirm","--cleanbuild","--clean","--log"],
                   cwd=w/"src",env=env,stdin=subprocess.DEVNULL,check=True)
if __name__=="__main__":main()
