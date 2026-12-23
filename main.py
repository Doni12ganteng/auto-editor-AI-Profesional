import os
import json
import uuid
import glob
import datetime
import threading
import subprocess
import urllib.request
import urllib.error
import flet as ft

CONFIG_FILE = "/sdcard/AutoEditor/config.json"

def load_api_key():
    try:
        if os.path.exists(CONFIG_FILE):
            return json.load(open(CONFIG_FILE)).get("api_key", "")
    except Exception:
        pass
    return ""

def save_api_key(key):
    try:
        os.makedirs("/sdcard/AutoEditor", exist_ok=True)
        json.dump({"api_key": key}, open(CONFIG_FILE, "w"))
    except Exception:
        pass

def get_ffmpeg_bin():
    for pattern in [
        "/data/app/**/com.clipper.autoeditorai*/lib/arm64/libffmpeg.so",
        "/data/app/*/*autoeditorai*/lib/arm64/libffmpeg.so",
        "/data/data/com.clipper.autoeditorai/lib/libffmpeg.so"
    ]:
        kandidat = glob.glob(pattern, recursive=True)
        if kandidat and os.path.exists(kandidat[0]):
            return kandidat[0]
    return "ffmpeg"

def kirim_audio_groq(url, api_key, audio_path):
    boundary = uuid.uuid4().hex
    parts = []
    fields = {"model": "whisper-large-v3-turbo", "response_format": "verbose_json", "language": "id"}
    for k, v in fields.items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    with open(audio_path, "rb") as f:
        audio_bytes = f.read()
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio.mp3\"\r\nContent-Type: audio/mpeg\r\n\r\n".encode())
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
    txt_status = ft.Text("Status: Siap digunakan (v2)", size=15, weight="bold")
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
            ffmpeg_cmd = get_ffmpeg_bin()
            api_key = api_input.value.strip()
            save_api_key(api_key)

            out_dir = "/sdcard/AutoEditor"
            os.makedirs(out_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            audio_temp = f"{out_dir}/temp_audio.mp3"
            srt_path = f"{out_dir}/subtitel.srt"
            video_final = f"{out_dir}/hasil_ai_{stamp}.mp4"
            base_url = "https://" + "api." + "groq" + ".com/openai/v1"

            set_status(f"1/4 Mengekstrak audio ({os.path.basename(ffmpeg_cmd)})...")
            subprocess.run([ffmpeg_cmd, "-y", "-i", state["video"], "-vn", "-ar", "16000", "-ac", "1", "-b:a", "64k", audio_temp], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            set_status("2/4 AI membuat Auto-Caption...")
            data_json = kirim_audio_groq(f"{base_url}/audio/transcriptions", api_key, audio_temp)

            def fmt(d):
                j, m, s = int(d // 3600), int((d % 3600) // 60), d % 60
                return f"{j:02d}:{m:02d}:{s:06.3f}".replace(".", ",")

            with open(srt_path, "w", encoding="utf-8") as f:
                for i, seg in enumerate(data_json.get("segments", []), 1):
                    f.write(f"{i}\n{fmt(seg['start'])} --> {fmt(seg['end'])}\n{seg['text'].strip().upper()}\n\n")

            judul_hook = hook_input.value.strip().upper()
            if not judul_hook:
                set_status("3/4 AI membuat Judul Hook...")
                payload = {
                    "model": "llama-3.1-8b-instant",
                    "messages": [
                        {"role": "system", "content": "Buat judul hook TikTok super singkat (maksimal 4 kata, huruf kapital semua, tanpa tanda kutip atau simbol) berdasarkan transkrip:"},
                        {"role": "user", "content": data_json.get("text", "")[:1000]}
                    ]
                }
                res_h = kirim_chat_groq(f"{base_url}/chat/completions", api_key, payload)
                judul_hook = res_h["choices"][0]["message"]["content"].strip().replace("'", "").replace('"', '')

            set_status("4/4 Merender Video 9:16 + Auto-Caption...")
            v_filter = (
                f"[0:v]crop=ih*9/16:ih,scale=1080:1920,"
                f"drawtext=text='{judul_hook}':fontcolor=white:fontsize=55:box=1:boxcolor=black@0.75:boxborderw=20:x=(w-text_w)/2:y=240:enable='between(t,0,5)',"
                f"subtitles={srt_path}:force_style='Alignment=2,MarginV=65,Fontname=Arial,Fontsize=16,PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2'[v]"
            )

            if state["musik"] and os.path.exists(state["musik"]):
                cmd = [
                    ffmpeg_cmd, "-y", "-i", state["video"], "-vn", "-stream_loop", "-1", "-i", state["musik"],
                    "-filter_complex", f"{v_filter};[1:a]volume=0.15[bg];[0:a][bg]amix=inputs=2:duration=first[a]",
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "fast", video_final
                ]
            else:
                cmd = [
                    ffmpeg_cmd, "-y", "-i", state["video"],
                    "-filter_complex", v_filter,
                    "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "fast", video_final
                ]

            subprocess.run(cmd)
            set_status(f"SELESAI! Tersimpan di:\n{video_final}", loading=False)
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

    page.add(
        ft.Text("AUTO-EDITOR CLIPPER AI", size=24, weight="bold"),
        api_input,
        hook_input,
        ft.ElevatedButton("1. PILIH VIDEO MENTAH", on_click=lambda _: picker_video.pick_files(allow_multiple=False)),
        txt_video,
        ft.ElevatedButton("2. PILIH MUSIK / VIDEO LATAR (OPSIONAL)", on_click=lambda _: picker_musik.pick_files(allow_multiple=False)),
        txt_musik,
        btn_mulai,
        progress,
        txt_status
    )

ft.app(target=main)
