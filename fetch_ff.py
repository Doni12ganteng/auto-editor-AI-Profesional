import urllib.request, tarfile, os, shutil

jni_dir = "build/flutter/android/app/src/main/jniLibs/arm64-v8a"
os.makedirs(jni_dir, exist_ok=True)

url = "https://" + "github." + "com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linuxarm64-gpl.tar.xz"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
with urllib.request.urlopen(req, timeout=180) as r, open("ff.tar.xz", "wb") as f:
    f.write(r.read())

with tarfile.open("ff.tar.xz", "r:xz") as tar:
    for member in tar.getmembers():
        if member.name.endswith("/bin/ffmpeg"):
            member.name = "libffmpeg.so"
            tar.extract(member, jni_dir)
            break

out_so = os.path.join(jni_dir, "libffmpeg.so")
os.chmod(out_so, 0o755)
print("Berhasil ekstrak:", out_so, os.path.getsize(out_so))
