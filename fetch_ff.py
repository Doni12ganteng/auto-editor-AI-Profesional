import urllib.request, tarfile, subprocess, os, glob

os.makedirs("assets", exist_ok=True)
url = "https://" + "ffmpeg." + "org/releases/ffmpeg-6.1.1.tar.xz"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
with urllib.request.urlopen(req, timeout=180) as r, open("ffmpeg-src.tar.xz", "wb") as f:
    f.write(r.read())

with tarfile.open("ffmpeg-src.tar.xz", "r:xz") as tar:
    tar.extractall(".")

ndk = sorted(glob.glob("/usr/local/lib/android/sdk/ndk/*"))[-1]
cc = f"{ndk}/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android24-clang"
cxx = f"{ndk}/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android24-clang++"
ar = f"{ndk}/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-ar"
ranlib = f"{ndk}/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-ranlib"
strip = f"{ndk}/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip"

cmd = [
    "./configure", "--target-os=android", "--arch=aarch64", "--cpu=armv8-a",
    "--enable-cross-compile", f"--cc={cc}", f"--cxx={cxx}", f"--ar={ar}", f"--ranlib={ranlib}", f"--strip={strip}",
    "--enable-static", "--disable-shared", "--disable-doc", "--disable-debug",
    "--disable-ffplay", "--disable-ffprobe", "--disable-asm", "--disable-vulkan",
    "--extra-ldflags=-static-libgcc -Wl,-z,max-page-size=16384"
]
subprocess.run(cmd, cwd="ffmpeg-6.1.1", check=True)
subprocess.run(["make", "-j4"], cwd="ffmpeg-6.1.1", check=True)
subprocess.run([strip, "ffmpeg-6.1.1/ffmpeg"], check=True)
os.replace("ffmpeg-6.1.1/ffmpeg", "assets/libffmpeg.so")
os.chmod("assets/libffmpeg.so", 0o755)
print("Sukses compile NDK libffmpeg.so:", os.path.getsize("assets/libffmpeg.so"))
