import urllib.request, tarfile, os

os.makedirs("assets", exist_ok=True)
url = "https://" + "github." + "com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linuxarm64-gpl.tar.xz"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
with urllib.request.urlopen(req, timeout=180) as r, open("ff.tar.xz", "wb") as f:
    f.write(r.read())

with tarfile.open("ff.tar.xz", "r:xz") as tar:
    for member in tar.getmembers():
        if member.name.endswith("/bin/ffmpeg"):
            member.name = "libffmpeg.so"
            tar.extract(member, "assets")
            break

os.chmod("assets/libffmpeg.so", 0o755)
print("Ukuran assets/libffmpeg.so:", os.path.getsize("assets/libffmpeg.so"))
