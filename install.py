"""Sets everything up inside this folder: a private Python environment and the official llama.cpp tools.
Run it again at any time: it only does what is missing.   python install.py [--cpu]"""
import hashlib, os, platform, re, shutil, subprocess, sys, tarfile, time, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__)); WIN = sys.platform == "win32"; TAG = "b13565"
URL = "https://github.com/ggml-org/llama.cpp/releases/download/%s/" % TAG
# Every download is compared with the SHA-256 recorded here. A changed file is refused.
FILES = {
    "win-cuda-13": [("llama-b13565-bin-win-cuda-13.5-x64.zip", 239827812, "29a4f4ef3df6160ad69497c1b9f48577e3f988f4d0e91d8c782592221f5cfa93"), ("cudart-llama-bin-win-cuda-13.5-x64.zip", 426314199, "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba")],
    "win-cuda-12": [("llama-b13565-bin-win-cuda-12.4-x64.zip", 407672675, "d1aa6e54e3eabce44715f04554cfa3adbfb48fc6312157c20a124794328014ee"), ("cudart-llama-bin-win-cuda-12.4-x64.zip", 391443627, "8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6")],
    "win-cpu": [("llama-b13565-bin-win-cpu-x64.zip", 27739596, "b04710b727a01a358d53fe5acc00db001967b2bc3db7b7821a4fac5e297c39ef")],
    "linux-cuda-13": [("llama-b13565-bin-ubuntu-cuda-13.5-x64.tar.gz", 237791884, "6762b1174bc8e473e7f14509e432d36f5f01f7e540ca788670aecf182486d9a6"), ("cudart-llama-b13565-bin-ubuntu-cuda-13.5-x64.tar.gz", 444080280, "37120d1632e7c015aa99966d5634945c84332b3602b55f5525d6e7e8d512ef07")],
    "linux-cpu": [("llama-b13565-bin-ubuntu-x64.tar.gz", 24812910, "154966e1b5e4378993fdf7d5258cff0c113943986776b8c982ce8ac3c25dca1b")],
}


def stop(t): print("\n" + t); sys.exit(1)


def pick():
    if platform.machine().lower() not in ("amd64", "x86_64") or not (WIN or sys.platform.startswith("linux")): stop("This version supports 64-bit Intel/AMD computers with Windows or Linux.")
    base = "win" if WIN else "linux"
    if "--cpu" in sys.argv: return base + "-cpu"
    try: out = subprocess.run(["nvidia-smi"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError): out = ""
    m = re.search(r"CUDA Version:\s*(\d+)\.(\d+)", out); v = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    if v >= (13, 0): return base + "-cuda-13"
    if WIN and v >= (12, 4): return "win-cuda-12"
    if v > (0, 0): print("  Your NVIDIA driver is too old for the graphics card version. Update it and run install.py again to use the card.")
    return base + "-cpu"


def fetch(name, size, sha, folder):
    p = os.path.join(folder, name); h = hashlib.sha256()
    if not (os.path.isfile(p) and os.path.getsize(p) == size):
        for k in range(4):
            try:
                have = os.path.getsize(p + ".part") if os.path.isfile(p + ".part") else 0
                if have < size:
                    with urllib.request.urlopen(urllib.request.Request(URL + name, headers={"Range": "bytes=%d-" % have} if have else {}), timeout=60) as r:
                        if have and r.status != 206: have = 0
                        with open(p + ".part", "ab" if have else "wb") as f:
                            shown = -1
                            while True:
                                c = r.read(1 << 20)
                                if not c: break
                                f.write(c); have += len(c); q = have * 100 // size
                                if q // 5 != shown: shown = q // 5; print("\r  %s  %d%% of %d MB   " % (name, q, size // 1000000), end="", flush=True)
                if have < size: raise OSError("the download stopped early")
                break
            except OSError as e:
                if k == 3: stop("The download failed: %s\nCheck the internet connection and start again. It carries on where it was." % e)
                time.sleep(3)
        print(); os.replace(p + ".part", p)
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 22), b""): h.update(c)
    if h.hexdigest() != sha: os.remove(p); stop("The downloaded file %s is not the expected one, so it was deleted. Please try again." % name)
    return p


def unpack(p, to):
    if p.endswith(".zip"):
        with zipfile.ZipFile(p) as z:
            for i in z.infolist():
                n = os.path.basename(i.filename)
                if n:
                    with z.open(i) as a, open(os.path.join(to, n), "wb") as b: shutil.copyfileobj(a, b, 1 << 22)
    else:
        with tarfile.open(p) as t:
            for m in t.getmembers():
                n = os.path.basename(m.name); out = os.path.join(to, n)
                if m.issym() and n and os.path.basename(m.linkname) == m.linkname:
                    if os.path.lexists(out): os.remove(out)
                    os.symlink(m.linkname, out)
                elif m.isfile() and n:
                    with t.extractfile(m) as a, open(out, "wb") as b: shutil.copyfileobj(a, b, 1 << 22)
                    os.chmod(out, m.mode & 0o755 | 0o600)


def main():
    if sys.version_info < (3, 10): stop("Python 3.10 or newer is needed. This is %s." % platform.python_version())
    py = os.path.join(HERE, ".venv", "Scripts" if WIN else "bin", "python" + (".exe" if WIN else ""))
    print("1/2  Python parts")
    if not os.path.isfile(py):
        try: import venv; venv.create(os.path.join(HERE, ".venv"), with_pip=True)
        except Exception as e: stop("The private Python environment could not be made: %s%s" % (e, "" if WIN else "\nOn Ubuntu or Debian first run: sudo apt install python3-venv"))
    if subprocess.run([py, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", os.path.join(HERE, "requirements.txt")]).returncode: stop("The Python parts could not be installed. Check the internet connection and start again.")
    print("2/2  Compression tools (llama.cpp %s)" % TAG)
    kind = pick(); to = os.path.join(HERE, "engine"); mark = os.path.join(to, "installed.txt"); want = TAG + " " + kind
    if not (os.path.isfile(mark) and open(mark).read().strip() == want):
        tmp = os.path.join(HERE, "engine-download"); new = to + ".new"; os.makedirs(tmp, exist_ok=True)
        need = sum(f[1] for f in FILES[kind]) * 3.5
        if shutil.disk_usage(HERE).free < need: stop("Not enough disk space. %.1f GB is needed for the tools." % (need / 1e9))
        print("  Version: " + kind); files = [fetch(*f, tmp) for f in FILES[kind]]; shutil.rmtree(new, ignore_errors=True); os.makedirs(new)
        for f in files: unpack(f, new)
        with open(os.path.join(new, "installed.txt"), "w") as f: f.write(want + "\n")
        shutil.rmtree(to, ignore_errors=True); os.replace(new, to); shutil.rmtree(tmp, ignore_errors=True)
    print("Ready.")


if __name__ == "__main__": main()
