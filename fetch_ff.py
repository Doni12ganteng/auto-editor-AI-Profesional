import urllib.request, subprocess, os, shutil

base = "https://" + "packages-cf." + "termux." + "dev/apt/termux-main/"
def ambil(u):
    r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(r).read()

pkg_index = ambil(base + "dists/stable/main/binary-aarch64/Packages").decode("utf-8", errors="ignore")

deb_url = ""
for block in pkg_index.split("\n\n"):
    if "Package: ffmpeg\n" in block:
        for line in block.splitlines():
            if line.startswith("Filename:"):
                deb_url = base + line.split(":", 1)[1].strip()
                break
        break

print("Downloading:", deb_url)
open("ffmpeg.deb", "wb").write(ambil(deb_url))
subprocess.run(["dpkg-deb", "-x", "ffmpeg.deb", "termux_ff"], check=True)
os.makedirs("build/flutter/android/app/src/main/jniLibs/arm64-v8a", exist_ok=True)
shutil.copy2("termux_ff/data/data/com.termux/files/usr/bin/ffmpeg", "build/flutter/android/app/src/main/jniLibs/arm64-v8a/libffmpeg.so")
os.chmod("build/flutter/android/app/src/main/jniLibs/arm64-v8a/libffmpeg.so", 0o755)
