import urllib.request, zipfile, os

os.makedirs("assets", exist_ok=True)
# Ambil biner ffmpeg kompilasi NDK Android resmi (ARM64 Bionic, alignment 64)
url = "https://" + "github." + "com/Aspect-build/ffmpeg-android/releases/download/4.4/ffmpeg-4.4-android-arm64.zip"
url2 = "https://" + "github." + "com/nicholasgordon/ffmpeg-android-prebuilt/releases/download/v4.4.1/ffmpeg-arm64-v8a.zip"
url3 = "https://" + "github." + "com/Khang-NT/ffmpeg-binary-android/releases/download/0.0.3/ffmpeg-arm64-v8a"

out_so = "assets/libffmpeg.so"
sukses = False

for u in [url, url2]:
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r, open("ff.zip", "wb") as f:
            f.write(r.read())
        with zipfile.ZipFile("ff.zip", "r") as z:
            for name in z.namelist():
                if name.endswith("ffmpeg"):
                    with open(out_so, "wb") as out_f:
                        out_f.write(z.read(name))
                    sukses = True
                    break
        if sukses:
            break
    except Exception:
        pass

if not sukses:
    req = urllib.request.Request(url3, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r, open(out_so, "wb") as f:
        f.write(r.read())

os.chmod(out_so, 0o755)
print("Ukuran NDK libffmpeg.so:", os.path.getsize(out_so))
