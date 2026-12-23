[app]
title = AutoEditor AI
package.name = autoeditorai
package.domain = org.clipper
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
source.include_patterns = bin_android/*
version = 1.0
requirements = python3,kivy==2.3.0,requests,urllib3,chardet,idna,certifi
orientation = portrait
fullscreen = 0
android.permissions = INTERNET,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_VIDEO,READ_MEDIA_AUDIO
android.api = 33
android.minapi = 24
android.ndk = 25b
android.sdk_path = /usr/local/lib/android/sdk
android.accept_sdk_license = True
android.archs = arm64-v8a
android.allow_backup = True
p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
