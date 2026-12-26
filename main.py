import os, json, uuid, shutil, tempfile, datetime, threading, subprocess, urllib.request, urllib.error
import flet as ft

WORK_DIR = tempfile.gettempdir()
CONFIG_FILE = os.path.join(WORK_DIR, "config.json")

def load_api_key():
    for p in ["/sdcard/AutoEditor/config.json", CONFIG_FILE]:
        try:
            if os.path.exists(p):
                return json.load(open(p)).get("api_key", "")
        except Exception:
            pass
    return ""

def save_api_key(key):
    for p in ["/sdcard/AutoEditor/config.json", CONFIG_FILE]:
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            json.dump({"api_key": key}, open(p, "w"))
        except Exception:
            pass

def get_ffmpeg_cmd():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for cand in [
        os.path.join(base_dir, "assets", "libffmpeg.so"),
        os.path.join(base_dir, "libffmpeg.so"),
        "assets/libffmpeg.so"
    ]:
        if os.path.exists(cand):
            dest = os.path.join(WORK_DIR, "libffmpeg.so")
            if not os.path.exists(dest) or os.path.getsize(dest) != os.path.getsize(cand):
                shutil.copy2(cand, dest)
                os.chmod(dest, 0o755)
            return ["/system/bin/linker64", dest]
    return ["ffmpeg"]

def ffrun(args, label="ffmpeg", timeout=180):
    """Jalankan FFmpeg dengan timeout agar tidak beku di Android 12,
    tambahkan -threads 2 untuk stabilitas ARM, dan tangkap error yang jelas."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            lines = [l for l in r.stderr.strip().splitlines() if l.strip()]
            tail = " | ".join(lines[-3:]) if lines else "(tanpa pesan error)"
            return False, f"{label} gagal (code {r.returncode}): {tail}"
        return True, ""
    except subprocess.TimeoutExpired:
        return False, f"{label} melebihi batas waktu ({timeout} detik) — FFmpeg kemungkinan beku di Android 12."
    except FileNotFoundError:
        return False, f"{label}: berkas FFmpeg tidak ditemukan di sistem."
    except Exception as e:
        return False, f"{label} error: {e}"

def kirim_audio_groq(url, api_key, audio_path):
    boundary = uuid.uuid4().hex
    parts = []
    fields = {"model": "whisper-large-v3-turbo", "response_format": "verbose_json", "language": "id"}
    for k, v in fields.items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    with open(audio_path, "rb") as f:
        audio_bytes = f.read()
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio.wav\"\r\nContent-Type: audio/wav\r\n\r\n".encode())
    parts.append(audio_bytes)
    parts.append(f"\r\n--{boundary}--\r\n".encode())
    req = urllib.request.Request(url, data=b"".join(parts), method="POST")
    req.add_header("Authorization", f"Bearer {api_key}")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    req.add_header("User-Agent", "AutoEditorAI/1.0")
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))

def kirim_chat_groq(url, api_key, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST")
    req.add_header("Authorization", f"Bearer {api_key}")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "AutoEditorAI/1.0")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))

def main(page: ft.Page):
    page.title = "AutoEditor AI"
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 20
    page.scroll = "auto"
    state = {"video": "", "musik": "", "fotos": []}
    txt_foto = ft.Text("Foto JJ: Belum dipilih (Opsional 1-3 Foto)", color="cyan")
    api_input = ft.TextField(label="API Key Groq (Tersimpan Otomatis)", value=load_api_key(), password=True, can_reveal_password=True)
    hook_input = ft.TextField(label="Judul Hook Manual (Kosong = AI Otomatis)")
    txt_video = ft.Text("Video: Belum dipilih", color="grey")
    txt_musik = ft.Text("Musik/Video Latar: Opsional (Kosong = Tanpa Musik)", color="grey")
    txt_status = ft.Text("Status: Siap digunakan (v12 - Fast Photo)", size=15, weight="bold")
    progress = ft.ProgressBar(visible=False)

    def on_video_picked(e: ft.FilePickerResultEvent):
        if e.files:
            state["video"] = e.files[0].path
            txt_video.value = f"Video: {e.files[0].name}"
            txt_video.color = "green"
            page.update()

    def on_musik_picked(e: ft.FilePickerResultEvent):
        if e.files:
            state["musik"] = e.files[0].path
            txt_musik.value = f"Musik: {e.files[0].name}"
            txt_musik.color = "green"
            page.update()

    picker_video = ft.FilePicker(on_result=on_video_picked)
    picker_musik = ft.FilePicker(on_result=on_musik_picked)
    def on_foto_picked(e):
        if e.files:
            state["fotos"] = [f.path for f in e.files[:3]]
            txt_foto.value = f"Foto JJ: {len(state['fotos'])} foto siap"
            page.update()
    picker_foto = ft.FilePicker(on_result=on_foto_picked)
    page.overlay.extend([picker_video, picker_musik, picker_foto])

    def set_status(msg, loading=True):
        txt_status.value = msg
        progress.visible = loading
        page.update()

    def proses_thread():
        try:
            ff_cmd = get_ffmpeg_cmd()
            if ff_cmd == ["ffmpeg"] and not shutil.which("ffmpeg"):
                set_status("FFmpeg tidak terpasang di sistem. Pasang ffmpeg untuk Android dulu.", loading=False)
                return
            api_key = api_input.value.strip()
            save_api_key(api_key)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            audio_temp = os.path.join(WORK_DIR, "temp_audio.wav")
            srt_temp = os.path.join(WORK_DIR, f"subtitel_{stamp}.srt")
            temp_out = os.path.join(WORK_DIR, f"hasil_ai_{stamp}.mp4")
            base_url = "https://" + "api" + chr(46) + "groq" + chr(46) + "com/openai/v1"
            if os.path.exists(audio_temp): os.remove(audio_temp)
            if yt_input.value.strip():
                set_status("0/4 Mengunduh Video YouTube via AI Clipper...")
                yt_url = yt_input.value.strip()
                if not yt_url.startswith("http"):
                    yt_url = "https://" + yt_url
                yt_raw = os.path.join(WORK_DIR, "yt_download.mp4")
                yt_clip = os.path.join(WORK_DIR, "yt_clip_45s.mp4")
                if os.path.exists(yt_raw): os.remove(yt_raw)
                for api_ep in ["https://" + "api.cobalt.tools/", "https://" + "https://kwiatekmiki.com"]:
                    try:
                        req_c = urllib.request.Request(
                            api_ep,
                            data=json.dumps({"url": yt_url, "videoQuality": "720"}).encode("utf-8"),
                            headers={"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
                        )
                        with urllib.request.urlopen(req_c, timeout=20) as resp_c:
                            cdata = json.loads(resp_c.read().decode("utf-8"))
                            dl_link = cdata.get("url")
                            if dl_link:
                                urllib.request.urlretrieve(dl_link, yt_raw)
                                break
                    except Exception:
                        pass
                if not os.path.exists(yt_raw) or os.path.getsize(yt_raw) < 10000:
                    try:
                        import yt_dlp
                        ydl_opts = {"outtmpl": yt_raw, "quiet": True, "no_warnings": True, "nocheckcertificate": True, "extractor_args": {"youtube": {"player_client": ["tv", "mweb"]}}}
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            ydl.download([yt_url])
                    except Exception as e_yt:
                        set_status(f"YouTube memblokir link ini. Solusi cepat: unduh videonya dulu ke Galeri lalu pilih di Tombol 1! ({str(e_yt)[:60]})", loading=False)
                        return
                if not os.path.exists(yt_raw):
                    set_status("Gagal mengunduh video dari Link YouTube.", loading=False)
                    return
                set_status("0.2/4 AI Mencari Poin Terbaik dari Video YouTube...")
                yt_aud = os.path.join(WORK_DIR, "yt_full_aud.wav")
                ok, err = ffrun(ff_cmd + ["-y", "-threads 2", "-i", yt_raw, "-vn", "-ar", "16000", "-ac", "1", "-t", "300", yt_aud], "Ekstrak audio YouTube", 120)
                if not ok:
                    set_status(err, loading=False)
                    return
                start_sec = 15
                if os.path.exists(yt_aud) and os.path.getsize(yt_aud) > 1000:
                    try:
                        w_data = kirim_audio_groq(f"https://groq.com", api_key, yt_aud)
                        segs = w_data.get("segments", [])
                        ringkas_seg = "\n".join([f"[{int(s['start'])}s] {s['text']}" for s in segs[:60]])
                        if ringkas_seg:
                            prompt_clip = f"Pilih 1 detik mulai (angka saja) dari transkrip berikut yang paling viral/berbobot untuk klip 20 detik:\n{ringkas_seg}\nJawab HANYA angkanya saja."
                            res_c = kirim_chat_groq("https://groq.com", api_key, {"model": "llama-3.1-8b-instant", "messages": [{"role": "user", "content": prompt_clip}]})
                            angka = "".join(filter(str.isdigit, res_c["choices"][0]["message"]["content"].strip()))
                            if angka: start_sec = int(angka)
                    except Exception:
                        pass
                ok, err = ffrun(ff_cmd + ["-y", "-threads 2", "-ss", str(start_sec), "-t", "20", "-i", yt_raw, "-c", "copy", yt_clip], "Potong klip YouTube", 120)
                if not ok:
                    set_status(err, loading=False)
                    return
                state["video"] = yt_clip if os.path.exists(yt_clip) else yt_raw
            set_status("1/4 Mengekstrak audio dari video...")
            ok, err = ffrun(ff_cmd + ["-y", "-threads 2", "-i", state["video"], "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", audio_temp], "Ekstrak audio video", 180)
            if not ok:
                set_status(err, loading=False)
                return
            transkrip_teks = ""
            if os.path.exists(audio_temp) and os.path.getsize(audio_temp) > 1000:
                set_status("2/4 AI membuat Auto-Caption...")
                try:
                    data_json = kirim_audio_groq(f"{base_url}/audio/transcriptions", api_key, audio_temp)
                    transkrip_teks = data_json.get("text", "")
                    def fmt(d):
                        j, m, s = int(d // 3600), int((d % 3600) // 60), d % 60
                        return f"{j:02d}:{m:02d}:{s:06.3f}".replace(".", ",")
                    with open(srt_temp, "w", encoding="utf-8") as f:
                        for i, seg in enumerate(data_json.get("segments", []), 1):
                            f.write(f"{i}\n{fmt(seg['start'])} --> {fmt(seg['end'])}\n{seg['text'].strip().upper()}\n\n")
                except Exception as we:
                    set_status(f"2/4 Catatan Whisper ({we}), lanjut render...")
            judul_hook = hook_input.value.strip().upper()
            if not judul_hook:
                set_status("3/4 AI membuat Judul Hook...")
                try:
                    sumber = transkrip_teks[:1000] if transkrip_teks.strip() else os.path.basename(state["video"])
                    payload = {"model": "llama-3.1-8b-instant", "messages": [{"role": "system", "content": "Buat judul hook TikTok super singkat (maksimal 4 kata, huruf kapital semua, tanpa tanda kutip) berdasarkan:"}, {"role": "user", "content": sumber}]}
                    res_h = kirim_chat_groq(f"{base_url}/chat/completions", api_key, payload)
                    judul_hook = res_h["choices"][0]["message"]["content"].strip().replace("'", "").replace('"', "")
                except Exception:
                    judul_hook = "TONTON SAMPAI HABIS"
            set_status("4/4 Merender Video 9:16 + Mixing Musik...")
            if state["fotos"]:
                set_status("0.5/4 Merakit Foto JJ + Kata-Kata...")
                dur_f = max(2.5, 12.0 / len(state["fotos"]))
                segs = []
                for idx, fp in enumerate(state["fotos"]):
                    so = os.path.join(WORK_DIR, f"fseg_{idx}.mp4")
                    ok, err = ffrun(ff_cmd + ["-y", "-threads 2", "-framerate", "1", "-loop", "1", "-t", str(dur_f), "-i", fp, "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1", "-r", "30", "-c:v", "mpeg4", "-pix_fmt", "yuv420p", "-q:v", "3", so], f"Render foto {idx+1}", 180)
                    if ok and os.path.exists(so): segs.append(so)
                if segs:
                    ltxt = os.path.join(WORK_DIR, "flist.txt")
                    with open(ltxt, "w") as lf:
                        for s in segs: lf.write(f"file '{s}'\n")
                    fvid = os.path.join(WORK_DIR, "foto_jj_out.mp4")
                    ok, err = ffrun(ff_cmd + ["-y", "-threads 2", "-f", "concat", "-safe", "0", "-i", ltxt, "-c", "copy", fvid], "Gabungkan foto JJ", 180)
                    if ok and os.path.exists(fvid):
                        if state["video"] and state["video"] != fvid:
                            y5 = os.path.join(WORK_DIR, "y5.mp4")
                            hyb = os.path.join(WORK_DIR, "hyb.mp4")
                            ok, err = ffrun(ff_cmd + ["-y", "-threads 2", "-i", state["video"], "-t", "5", "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1", "-r", "30", "-an", "-c:v", "mpeg4", "-pix_fmt", "yuv420p", "-q:v", "3", y5], "Potong video awal 5s", 180)
                            if ok and os.path.exists(y5):
                                with open(ltxt, "w") as lf:
                                    lf.write(f"file '{y5}'\n")
                                    lf.write(f"file '{fvid}'\n")
                                ok, err = ffrun(ff_cmd + ["-y", "-threads 2", "-f", "concat", "-safe", "0", "-i", ltxt, "-c", "copy", hyb], "Gabungkan video + foto", 180)
                                if ok and os.path.exists(hyb): state["video"] = hyb
                        else:
                            state["video"] = fvid
            gaya = preset_dropdown.value
            if gaya in ["AM Jedag-Jedug Bounce", "CapCut Pioneer JJ Foto + Kata"]:
                v_filter = "[0:v]crop=ih*9/16:ih,scale=1280:2276,crop=1080:1920:0:0[base];color=c=white@0.42:s=1080x1920[fl];[base][fl]overlay=shortest=1[v]"
            elif gaya == "CapCut Smooth Cinematic":
                v_filter = "[0:v]crop=ih*9/16:ih,scale=1080:1920[v]"
            elif gaya == "TikTok Viral Neon Frame":
                v_filter = "[0:v]crop=ih*9/16:ih,scale=1020:1820,pad=1080:1920:30:50:color=0x00FFCC[v]"
            else:
                v_filter = "[0:v]crop=ih*9/16:ih,scale=1080:1920[v]"
            if state["musik"] and os.path.exists(state["musik"]):
                cek_a = subprocess.run(ff_cmd + ["-i", state["video"]], capture_output=True, text=True, timeout=60).stderr
                has_audio = "Audio:" in cek_a
                a_filter = "[1:a]volume=0.25[bg];[0:a][bg]amix=inputs=2:duration=first[a]" if has_audio else "[1:a]volume=0.25[a]"
                cmd = ff_cmd + ["-y", "-threads 2", "-i", state["video"], "-stream_loop", "-1", "-vn", "-i", state["musik"], "-filter_complex", f"{v_filter};{a_filter}", "-map", "[v]", "-map", "[a]", "-c:v", "mpeg4", "-pix_fmt", "yuv420p", "-q:v", "3", "-c:a", "aac", "-b:a", "128k", temp_out]
            else:
                cmd = ff_cmd + ["-y", "-threads 2", "-i", state["video"], "-filter_complex", v_filter, "-map", "[v]", "-map", "0:a?", "-c:v", "mpeg4", "-pix_fmt", "yuv420p", "-q:v", "3", "-c:a", "aac", "-b:a", "128k", temp_out]
            ok, err = ffrun(cmd, "Render video akhir", 300)
            if not ok:
                set_status(err, loading=False)
                return
            if not os.path.exists(temp_out) or os.path.getsize(temp_out) == 0:
                set_status("FFmpeg render selesai tetapi berkas hasil kosong.", loading=False)
                return
            final_path = temp_out
            for folder in ["/sdcard/AutoEditor", "/sdcard/Download"]:
                try:
                    os.makedirs(folder, exist_ok=True)
                    dest = os.path.join(folder, f"hasil_ai_{stamp}.mp4")
                    shutil.copy2(temp_out, dest)
                    if os.path.exists(srt_temp): shutil.copy2(srt_temp, os.path.join(folder, f"subtitel_{stamp}.srt"))
                    final_path = dest
                    break
                except Exception: pass
            set_status(f"SELESAI!\nHook AI: {judul_hook}\nTersimpan di:\n{final_path}", loading=False)
        except Exception as e:
            set_status(f"Error: {str(e)}", loading=False)
        finally:
            btn_mulai.disabled = False
            page.update()

    def mulai_klik(e):
        if not api_input.value.strip():
            set_status("Masukkan API Key Groq dulu!", loading=False)
            return
        if not state["video"] and not yt_input.value.strip() and not state["fotos"]:
            set_status("Pilih Video Mentah atau Tempel Link YouTube dulu!", loading=False)
            return
        btn_mulai.disabled = True
        page.update()
        threading.Thread(target=proses_thread, daemon=True).start()

    yt_input = ft.TextField(label="Link YouTube (Opsional - Auto Download & Clip)", hint_text="https://youtu.be...", border_color="red")
    preset_dropdown = ft.Dropdown(
        label="Pilih Template / Preset Editor",
        value="AM Jedag-Jedug Bounce",
        options=[
            ft.dropdown.Option("CapCut Pioneer JJ Foto + Kata"),
            ft.dropdown.Option("AM Jedag-Jedug Bounce"),
            ft.dropdown.Option("CapCut Smooth Cinematic"),
            ft.dropdown.Option("TikTok Viral Neon Frame"),
            ft.dropdown.Option("Clean HD 9:16"),
        ]
    )
    btn_mulai = ft.ElevatedButton("3. MULAI EDIT OTOMATIS AI", on_click=mulai_klik, bgcolor="green", color="white", height=55)
    page.add(ft.ListView(expand=True, spacing=10, controls=[ft.Text("AUTO-EDITOR CLIPPER AI", size=24, weight="bold"), api_input, yt_input, preset_dropdown, hook_input, ft.ElevatedButton("1. PILIH VIDEO MENTAH", on_click=lambda _: picker_video.pick_files(allow_multiple=False)), txt_video, ft.ElevatedButton("2. PILIH MUSIK / VIDEO LATAR (OPSIONAL)", on_click=lambda _: picker_musik.pick_files(allow_multiple=False)), txt_musik, ft.ElevatedButton("2B. PILIH FOTO JJ (1-3 FOTO)", on_click=lambda _: picker_foto.pick_files(allow_multiple=True)), txt_foto, btn_mulai, progress, txt_status]))

ft.app(target=main)
