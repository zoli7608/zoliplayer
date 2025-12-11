[app]
title = ZoliPlayer
package.name = zoliplayer
package.domain = org.example
source.dir = .
source.include_exts = py,png,jpg,kv,txt,xml
version = 1.0
orientation = portrait
android.permissions = READ_EXTERNAL_STORAGE, WRITE_EXTERNAL_STORAGE, FOREGROUND_SERVICE
requirements = python3,kivy,pyjnius
android.api = 33
android.minapi = 24
android.arch = armeabi-v7a
android.entrypoint = org.kivy.android.PythonActivity
android.private_storage = True
