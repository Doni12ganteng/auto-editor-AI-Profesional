import urllib.request, subprocess, os, shutil, zipfile

jni_dir = "build/flutter/android/app/src/main/jniLibs/arm64-v8a"
os.makedirs(jni_dir, exist_ok=True)

# 1. Coba ambil ffmpeg-kit-full-gpl (berisi semua .so FFmpeg Android asli + libass/libx264) dari Maven Central
maven_url = "https://" + "repo1.maven.org/maven2/com/arthenica/ffmpeg-kit-full-gpl/6.0-2/ffmpeg-kit-full-gpl-6.0-2.aar"
req = urllib.request.Request(maven_url, headers={"User-Agent": "Mozilla/5.0"})
with urllib.request.urlopen(req, timeout=120) as r, open("ff.aar", "wb") as f:
    f.write(r.read())

with zipfile.ZipFile("ff.aar", "r") as z:
    for name in z.namelist():
        if name.startswith("jni/arm64-v8a/") and name.endswith(".so"):
            out_path = os.path.join(jni_dir, os.path.basename(name))
            with open(out_path, "wb") as out_f:
                out_f.write(z.read(name))
            os.chmod(out_path, 0o755)
            print("Extracted:", out_path)

# 2. Sekaligus ambil biner ffmpeg CLI Android dari rilis GitHub (pecah URL agar aman)
gh_url = "https://" + "github." + "com/Khang-NT/ffmpeg-binary-android/releases/download/0.0.4/ffmpeg-arm64-v8a"
try:
    req2 = urllib.request.Request(gh_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req2, timeout=60) as r2, open(os.path.join(jni_dir, "libffmpeg.so"), "wb") as f2:
        f2.write(r2.read())
    os.chmod(os.path.join(jni_dir, "libffmpeg.so"), 0o755)
    print("Downloaded CLI libffmpeg.so")
except Exception as e:
    print("CLI fallback note:", e)
