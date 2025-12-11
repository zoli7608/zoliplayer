# main.py - ZoliPlayer (Kivy) - Full mode
# - Uses Android MediaPlayer via pyjnius
# - Tries to use AndroidX NotificationCompat for APK build (if available)
# - Falls back gracefully when run from Pydroid (no notification)
from kivy.app import App
from kivy.lang import Builder
from kivy.clock import Clock
from kivy.properties import StringProperty, BooleanProperty, NumericProperty, ListProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.core.window import Window
from threading import Thread
import os, sys, traceback

KV = '''
<RootWidget>:
    orientation: 'vertical'
    padding: dp(8)
    spacing: dp(8)

    BoxLayout:
        size_hint_y: None
        height: dp(48)
        canvas.before:
            Color:
                rgba: (0.13, 0.56, 0.95, 1)  # kék
            Rectangle:
                pos: self.pos
                size: self.size
        Label:
            text: "ZoliPlayer"
            color: (1,1,1,1)
            font_size: '20sp'
            bold: True
            halign: 'left'
            valign: 'middle'

    BoxLayout:
        orientation: 'horizontal'
        size_hint_y: None
        height: dp(40)
        spacing: dp(8)
        Button:
            text: "Frissít"
            on_release: root.scan_files()
        Button:
            text: "Mappa: Music"
            on_release: root.set_folder('MUSIC')
        Button:
            text: "Mappa: Downloads"
            on_release: root.set_folder('DOWNLOADS')

    ScrollView:
        do_scroll_x: False
        GridLayout:
            id: grid
            cols: 1
            size_hint_y: None
            height: self.minimum_height
            row_default_height: dp(48)
            spacing: dp(4)

    Label:
        id: lbl_current
        text: root.current_title
        size_hint_y: None
        height: dp(32)
        text_size: self.width - dp(16), None
        halign: 'center'
        valign: 'middle'

    BoxLayout:
        size_hint_y: None
        height: dp(48)
        orientation: 'vertical'
        Slider:
            id: seekbar
            min: 0
            max: 100
            value: root.seek_position
            on_touch_up: root.on_seek_touch_up(*args)
            on_touch_down: root.on_seek_touch_down(*args)

    BoxLayout:
        size_hint_y: None
        height: dp(60)
        spacing: dp(12)
        padding: dp(8)
        Button:
            text: "⏮️"
            on_release: root.prev()
        Button:
            text: root.play_button_text
            on_release: root.play_pause()
        Button:
            text: "⏭️"
            on_release: root.next()
'''

try:
    from jnius import autoclass, cast
    ANDROID = True
except Exception as e:
    ANDROID = False
    autoclass = None
    cast = None

if ANDROID:
    try:
        PythonActivity = autoclass('org.kivy.android.PythonActivity')
        Environment = autoclass('android.os.Environment')
        MediaPlayer = autoclass('android.media.MediaPlayer')
        Uri = autoclass('android.net.Uri')
        Build = autoclass('android.os.Build')
        Context = autoclass('android.content.Context')
        Intent = autoclass('android.content.Intent')
        PendingIntent = autoclass('android.app.PendingIntent')
        NotificationManager = autoclass('android.app.NotificationManager')
        try:
            NotificationCompatBuilder = autoclass('androidx.core.app.NotificationCompat$Builder')
            NotificationManagerCompat = autoclass('androidx.core.app.NotificationManagerCompat')
        except Exception:
            try:
                NotificationCompatBuilder = autoclass('android.support.v4.app.NotificationCompat$Builder')
                NotificationManagerCompat = autoclass('android.support.v4.app.NotificationManagerCompat')
            except Exception:
                NotificationCompatBuilder = None
                NotificationManagerCompat = None
    except Exception as e:
        PythonActivity = None
        Environment = None
        MediaPlayer = None
        Uri = None
        NotificationCompatBuilder = None
        NotificationManagerCompat = None

from kivy.metrics import dp
from kivy.uix.button import Button
class ListItem(Button):
    pass

class RootWidget(BoxLayout):
    current_title = StringProperty("Nincs lejátszás")
    play_button_text = StringProperty("▶️")
    seek_position = NumericProperty(0)
    is_playing = BooleanProperty(False)
    playlist = ListProperty([])
    current_index = NumericProperty(-1)
    _player = None
    _length_ms = NumericProperty(0)
    _seeking = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        Clock.schedule_once(lambda dt: self.scan_files(), 0.5)
        Clock.schedule_interval(self._update_seek, 0.5)
        if ANDROID:
            Thread(target=self._ensure_notification_channel, daemon=True).start()

    def _ensure_notification_channel(self):
        try:
            if ANDROID and Build.VERSION.SDK_INT >= 26 and PythonActivity:
                app = PythonActivity.mActivity
                nm = cast(NotificationManager, app.getSystemService(Context.NOTIFICATION_SERVICE))
                channel = autoclass('android.app.NotificationChannel')("zoliplayer_channel", "ZoliPlayer", 3)
                nm.createNotificationChannel(channel)
        except Exception as e:
            print("notify channel err:", e)

    def set_folder(self, which):
        if not ANDROID or not Environment:
            self.scan_files(folder=None)
            return
        if which == 'MUSIC':
            fold = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MUSIC).getAbsolutePath()
        else:
            fold = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS).getAbsolutePath()
        self.scan_files(folder=fold)

    def scan_files(self, folder=None):
        files = []
        try:
            if ANDROID and Environment:
                targets = []
                if folder:
                    targets = [folder]
                else:
                    m = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MUSIC).getAbsolutePath()
                    d = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS).getAbsolutePath()
                    targets = [m, d]
                for t in targets:
                    if t and os.path.exists(t):
                        for fn in sorted(os.listdir(t)):
                            low = fn.lower()
                            if low.endswith(('.mp3', '.m4a', '.wav', '.ogg')):
                                files.append(os.path.join(t, fn))
            else:
                folder_local = folder or os.path.join(os.getcwd(), 'music')
                if os.path.exists(folder_local):
                    for fn in sorted(os.listdir(folder_local)):
                        if fn.lower().endswith(('.mp3', '.m4a', '.wav', '.ogg')):
                            files.append(os.path.join(folder_local, fn))
        except Exception as e:
            print('scan err', e)
        self.playlist = files
        self._rebuild_list()

    def _rebuild_list(self):
        grid = self.ids.grid
        grid.clear_widgets()
        for i, p in enumerate(self.playlist):
            b = ListItem(text=os.path.basename(p), size_hint_y=None, height=dp(48))
            b.index = i
            b.bind(on_release=lambda inst: self._on_item_click(inst))
            grid.add_widget(b)

    def _on_item_click(self, inst):
        try:
            idx = inst.index
            self.play_index(idx)
        except Exception as e:
            print('item click err', e)

    def play_index(self, index):
        if index < 0 or index >= len(self.playlist):
            return
        self.current_index = index
        self._start_player(self.playlist[index])

    def _start_player(self, path):
        try:
            if self._player:
                try:
                    self._player.stop()
                    self._player.reset()
                    self._player.release()
                except:
                    pass
            if ANDROID and MediaPlayer and PythonActivity and Uri:
                app = PythonActivity.mActivity
                uri = Uri.parse("file://" + path)
                player = MediaPlayer()
                player.setDataSource(app.getApplicationContext(), uri)
                player.prepare()
                player.start()
                self._player = player
                try:
                    self._length_ms = player.getDuration()
                except:
                    self._length_ms = 0
            else:
                print("Native MediaPlayer not available in this environment.")
                return
            self.is_playing = True
            self.play_button_text = "⏸️"
            self.current_title = os.path.basename(path)
            Thread(target=self._show_notification, daemon=True).start()
        except Exception as e:
            print("start player err", e)
            traceback.print_exc()

    def play_pause(self):
        try:
            if not self._player:
                if self.playlist:
                    self.play_index(0)
                return
            if self._player.isPlaying():
                self._player.pause()
                self.is_playing = False
                self.play_button_text = "▶️"
            else:
                self._player.start()
                self.is_playing = True
                self.play_button_text = "⏸️"
            Thread(target=self._show_notification, daemon=True).start()
        except Exception as e:
            print("playpause err", e)

    def next(self):
        if not self.playlist:
            return
        self.current_index = (self.current_index + 1) % len(self.playlist)
        self.play_index(self.current_index)

    def prev(self):
        if not self.playlist:
            return
        self.current_index = (self.current_index - 1) % len(self.playlist)
        self.play_index(self.current_index)

    def _update_seek(self, dt):
        if self._player and not self._seeking:
            try:
                pos = self._player.getCurrentPosition()
                if self._length_ms and self._length_ms > 0:
                    self.seek_position = (pos / self._length_ms) * 100
                else:
                    self.seek_position = 0
                if self._length_ms and pos >= self._length_ms - 200:
                    self.next()
            except Exception as e:
                pass

    def on_seek_touch_down(self, instance, touch):
        if instance.collide_point(*touch.pos):
            self._seeking = True

    def on_seek_touch_up(self, instance, touch):
        if instance.collide_point(*touch.pos):
            try:
                value = instance.value
                if self._player and self._length_ms > 0:
                    ms = int((value / 100.0) * self._length_ms)
                    self._player.seekTo(ms)
            except Exception as e:
                print("seek err", e)
        self._seeking = False

    def _show_notification(self):
        try:
            if not ANDROID:
                return
            ctx = PythonActivity.mActivity.getApplicationContext()
            nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE)
            title = "ZoliPlayer"
            text = self.current_title or "Zene lejátszás"
            if NotificationCompatBuilder:
                builder = NotificationCompatBuilder(ctx, "zoliplayer_channel")
                builder.setContentTitle(title)
                builder.setContentText(text)
                builder.setSmallIcon(ctx.getApplicationInfo().icon)
                builder.setOngoing(True)
                notif = builder.build()
                nm.notify(1001, notif)
            else:
                try:
                    Notification = autoclass('android.app.Notification')
                    notif = Notification()
                    nm.notify(1001, notif)
                except Exception as e:
                    print("No notification available:", e)
        except Exception as e:
            print("notif err", e)

class ZoliApp(App):
    def build(self):
        self.title = "ZoliPlayer"
        Window.clearcolor = (0.93, 0.96, 1, 1)
        Builder.load_string(KV)
        return RootWidget()

if __name__ == '__main__':
    ZoliApp().run()
