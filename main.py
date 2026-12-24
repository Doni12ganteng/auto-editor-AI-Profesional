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
    state = {"video": "", "musik": ""}
    api_input = ft.TextField(label="API Key Groq (Tersimpan Otomatis)", value=load_api_key(), password=True, can_reveal_password=True)
    hook_input = ft.TextField(label="Judul Hook Manual (Kosong = AI Otomatis)")
    txt_video = ft.Text("Video: Belum dipilih", color="grey")
    txt_musik = ft.Text("Musik/Video Latar: Opsional (Kosong = Tanpa Musik)", color="grey")
    txt_status = ft.Text("Status: Siap digunakan (v7)", size=15, weight="bold")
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
    page.overlay.extend([picker_video, picker_musik])

    def set_status(msg, loading=True):
        txt_status.value = msg
        progress.visible = loading
        page.update()

    def proses_thread():
        try:
            ff_prefix = get_ffmpeg_cmd()
            api_key = api_input.value.strip()
            save_api_key(api_key)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            audio_temp = os.path.join(WORK_DIR, "temp_audio.wav")
            srt_temp = os.path.join(WORK_DIR, f"subtitel_{stamp}.srt")
            temp_out = os.path.join(WORK_DIR, f"hasil_ai_{stamp}.mp4")
            base_url = "https://" + "api" + chr(46) + "groq" + chr(46) + "com/openai/v1"
            if os.path.exists(audio_temp): os.remove(audio_temp)
            set_status("1/4 Mengekstrak audio dari video...")
            subprocess.run(ff_prefix + ["-y", "-i", state["video"], "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", audio_temp], capture_output=True, text=True)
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
            safe_hook = judul_hook.replace(":", "").replace("'", "").replace("\"", "")
            srt_layer = f",subtitles={srt_temp}:force_style='FontSize=18,PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=3,Bold=1,Alignment=2,MarginV=120'" if os.path.exists(srt_temp) and os.path.getsize(srt_temp) > 10 else ""
            jj_zoom = "scale=1240:2200,crop=1080:1920:'(iw-1080)/2 + sin(t*12)*18':'(ih-1920)/2 + cos(t*12)*18'"
            jj_flash = "eq=brightness='if(lt(mod(t,0.6),0.08),0.18,0.02)':contrast=1.12:saturation=1.25,unsharp=5:5:0.8"
            hook_anim = f"drawtext=text='{safe_hook}':fontcolor=white:fontsize=54:box=1:boxcolor=black@0.75:boxborderw=24:x=(w-text_w)/2:y='if(lt(t,0.4), -100 + (t/0.4)*320, 220)':enable='between(t,0,4.5)'"
            v_filter = f"[0:v]crop=ih*9/16:ih,{jj_zoom},{jj_flash},{hook_anim}{srt_layer}[v]"
            if state["musik"] and os.path.exists(state["musik"]):
                cek_a = subprocess.run(ff_prefix + ["-i", state["video"]], capture_output=True, text=True).stderr
                has_audio = "Audio:" in cek_a
                a_filter = "[1:a]volume=0.25[bg];[0:a][bg]amix=inputs=2:duration=first[a]" if has_audio else "[1:a]volume=0.25[a]"
                cmd = ff_prefix + ["-y", "-i", state["video"], "-stream_loop", "-1", "-vn", "-i", state["musik"], "-filter_complex", f"{v_filter};{a_filter}", "-map", "[v]", "-map", "[a]", "-c:v", "mpeg4", "-q:v", "3", "-c:a", "aac", "-b:a", "128k", temp_out]
            else:
                cmd = ff_prefix + ["-y", "-i", state["video"], "-filter_complex", v_filter, "-map", "[v]", "-map", "0:a?", "-c:v", "mpeg4", "-q:v", "3", "-c:a", "aac", "-b:a", "128k", temp_out]
            r2 = subprocess.run(cmd, capture_output=True, text=True)
            if not os.path.exists(temp_out) or os.path.getsize(temp_out) == 0:
                set_status(f"FFmpeg gagal render ({r2.returncode}): {r2.stderr[-150:]}", loading=False)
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
        if not state["video"]:
            set_status("Pilih Video Mentah dulu!", loading=False)
            return
        btn_mulai.disabled = True
        page.update()
        threading.Thread(target=proses_thread, daemon=True).start()

    btn_mulai = ft.ElevatedButton("3. MULAI EDIT OTOMATIS AI", on_click=mulai_klik, bgcolor="green", color="white", height=55)
    page.add(ft.Text("AUTO-EDITOR CLIPPER AI", size=24, weight="bold"), api_input, hook_input, ft.ElevatedButton("1. PILIH VIDEO MENTAH", on_click=lambda _: picker_video.pick_files(allow_multiple=False)), txt_video, ft.ElevatedButton("2. PILIH MUSIK / VIDEO LATAR (OPSIONAL)", on_click=lambda _: picker_musik.pick_files(allow_multiple=False)), txt_musik, btn_mulai, progress, txt_status)

ft.app(target=main)
