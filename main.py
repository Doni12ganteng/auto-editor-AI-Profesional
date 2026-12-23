import os
import stat
import json
import uuid
import shutil
import threading
import subprocess
import urllib.request
import urllib.error
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.popup import Popup
from kivy.clock import Clock
from kivy.utils import platform

if platform == 'android':
    from android.permissions import request_permissions, Permission
    request_permissions([
        Permission.READ_EXTERNAL_STORAGE,
        Permission.WRITE_EXTERNAL_STORAGE,
        Permission.READ_MEDIA_VIDEO,
        Permission.READ_MEDIA_AUDIO
    ])

def get_ffmpeg_bin():
    if platform == 'android':
        app_dir = App.get_running_app().user_data_dir
        dest = os.path.join(app_dir, "ffmpeg")
        src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin_android", "ffmpeg")
        if not os.path.exists(dest) and os.path.exists(src):
            shutil.copy2(src, dest)
            os.chmod(dest, os.stat(dest).st_mode | stat.S_IEXEC)
        if os.path.exists(dest):
            return dest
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
    body = b"".join(parts)
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Authorization", f"Bearer {api_key}")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    req.add_header("User-Agent", "AutoEditorAI/1.0")
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))

def kirim_chat_groq(url, api_key, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Authorization", f"Bearer {api_key}")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "AutoEditorAI/1.0")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))

class AutoEditorLayout(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation='vertical', padding=30, spacing=20, **kwargs)
        self.video_path = ""
        self.musik_path = ""

        self.add_widget(Label(text="AUTO-EDITOR CLIPPER AI", font_size='22sp', bold=True, size_hint_y=None, height=80))

        self.api_input = TextInput(hint_text="Tempel API Key Groq (gsk_...)", multiline=False, size_hint_y=None, height=90)
        self.add_widget(self.api_input)

        self.hook_input = TextInput(hint_text="Judul Hook Manual (Kosongkan = AI Otomatis)", multiline=False, size_hint_y=None, height=90)
        self.add_widget(self.hook_input)

        self.btn_video = Button(text="1. PILIH VIDEO MENTAH", size_hint_y=None, height=100, background_color=(0.2, 0.6, 1, 1))
        self.btn_video.bind(on_release=lambda x: self.buka_file("video"))
        self.add_widget(self.btn_video)

        self.btn_musik = Button(text="2. PILIH MUSIK LATAR (MP3)", size_hint_y=None, height=100, background_color=(0.2, 0.6, 1, 1))
        self.btn_musik.bind(on_release=lambda x: self.buka_file("musik"))
        self.add_widget(self.btn_musik)

        self.btn_proses = Button(text="3. MULAI EDIT OTOMATIS AI", size_hint_y=None, height=120, bold=True, background_color=(0.1, 0.8, 0.3, 1))
        self.btn_proses.bind(on_release=self.mulai_proses)
        self.add_widget(self.btn_proses)

        self.status_label = Label(text="Status: Siap digunakan", font_size='16sp', halign='center')
        self.add_widget(self.status_label)

    def buka_file(self, tipe):
        start_dir = "/sdcard" if os.path.exists("/sdcard") else "/"
        chooser = FileChooserListView(path=start_dir)
        popup = Popup(title=f"Pilih File {tipe.upper()}", content=chooser, size_hint=(0.95, 0.9))

        def pilih(instance, selection, touch):
            if selection:
                path = selection[0]
                if tipe == "video":
                    self.video_path = path
                    self.btn_video.text = f"Video: {os.path.basename(path)}"
                else:
                    self.musik_path = path
                    self.btn_musik.text = f"Musik: {os.path.basename(path)}"
                popup.dismiss()

        chooser.bind(on_submit=pilih)
        popup.open()

    def update_status(self, teks):
        Clock.schedule_once(lambda dt: setattr(self.status_label, 'text', teks))

    def mulai_proses(self, instance):
        if not self.api_input.text.strip():
            self.update_status("Error: Masukkan API Key Groq terlebih dahulu!")
            return
        if not self.video_path or not self.musik_path:
            self.update_status("Error: Pilih file Video dan Musik terlebih dahulu!")
            return

        self.btn_proses.disabled = True
        threading.Thread(target=self.jalankan_ai, daemon=True).start()

    def jalankan_ai(self):
        try:
            ffmpeg_cmd = get_ffmpeg_bin()
            api_key = self.api_input.text.strip()
            out_dir = "/sdcard/AutoEditor"
            os.makedirs(out_dir, exist_ok=True)
            audio_temp = f"{out_dir}/temp_audio.mp3"
            srt_path = f"{out_dir}/subtitel.srt"
            video_final = f"{out_dir}/hasil_apk_ai.mp4"
            base_url = "https://" + "api." + "groq" + ".com/openai/v1"

            self.update_status("1/4 Mengekstrak audio dari video...")
            subprocess.run([ffmpeg_cmd, "-y", "-i", self.video_path, "-vn", "-ar", "16000", "-ac", "1", "-b:a", "64k", audio_temp], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            self.update_status("2/4 AI membuat Auto-Caption...")
            data_json = kirim_audio_groq(f"{base_url}/audio/transcriptions", api_key, audio_temp)

            def fmt(d):
                j, m, s = int(d // 3600), int((d % 3600) // 60), d % 60
                return f"{j:02d}:{m:02d}:{s:06.3f}".replace(".", ",")

            with open(srt_path, "w", encoding="utf-8") as f:
                for i, seg in enumerate(data_json.get("segments", []), 1):
                    f.write(f"{i}\n{fmt(seg['start'])} --> {fmt(seg['end'])}\n{seg['text'].strip().upper()}\n\n")

            judul_hook = self.hook_input.text.strip().upper()
            if not judul_hook:
                self.update_status("3/4 AI membuat Judul Hook...")
                payload = {
                    "model": "llama-3.1-8b-instant",
                    "messages": [
                        {"role": "system", "content": "Buat judul hook TikTok super singkat (maksimal 4 kata, huruf kapital semua, tanpa tanda kutip atau simbol) berdasarkan transkrip:"},
                        {"role": "user", "content": data_json.get("text", "")[:1000]}
                    ]
                }
                res_h = kirim_chat_groq(f"{base_url}/chat/completions", api_key, payload)
                judul_hook = res_h["choices"][0]["message"]["content"].strip().replace("'", "").replace('"', '')

            self.update_status("4/4 Merender Video 9:16 + Efek + Musik...")
            vf = (
                f"[0:v]crop=ih*9/16:ih,scale=1080:1920,"
                f"drawtext=text='{judul_hook}':fontcolor=white:fontsize=55:box=1:boxcolor=black@0.75:boxborderw=20:x=(w-text_w)/2:y=240:enable='between(t,0,5)',"
                f"subtitles={srt_path}:force_style='Alignment=2,MarginV=65,Fontname=Arial,Fontsize=16,PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2'[v];"
                f"[1:a]volume=0.15[bg];[0:a][bg]amix=inputs=2:duration=first[a]"
            )
            subprocess.run([
                ffmpeg_cmd, "-y", "-i", self.video_path, "-stream_loop", "-1", "-i", self.musik_path,
                "-filter_complex", vf, "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-preset", "fast", video_final
            ])

            self.update_status(f"SELESAI! Tersimpan di:\n{video_final}")
        except urllib.error.HTTPError as he:
            self.update_status(f"Gagal API ({he.code}): {he.read().decode()[:80]}")
        except Exception as e:
            self.update_status(f"Error: {str(e)}")
        finally:
            Clock.schedule_once(lambda dt: setattr(self.btn_proses, 'disabled', False))

class AutoEditorApp(App):
    def build(self):
        return AutoEditorLayout()

if __name__ == "__main__":
    AutoEditorApp().run()
