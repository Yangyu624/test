"""
番茄钟桌面应用 — Pomodoro Timer
"""

import tkinter as tk
from tkinter import messagebox
import time
import json
import os
import platform
from threading import Thread

_IS_WINDOWS = platform.system() == "Windows"

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pomodoro_config.json")

DEFAULT_CONFIG = {
    "work": 25,
    "short_break": 5,
    "long_break": 15,
    "long_break_interval": 4,
    "auto_start_break": False,
    "auto_start_work": False,
    "sound_enabled": True,
    "always_on_top": False,
}

COLORS = {
    "bg": "#1a1a2e",
    "card": "#16213e",
    "accent": "#e94560",
    "accent2": "#0f3460",
    "text": "#eaeaea",
    "text_secondary": "#a0a0b0",
    "success": "#4ecca3",
    "warning": "#ffc107",
}


class Settings:
    def __init__(self):
        self.data = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        try:
            with open(CONFIG_FILE, "r") as f:
                stored = json.load(f)
                self.data.update(stored)
        except (FileNotFoundError, json.JSONDecodeError):
            pass

    def save(self):
        with open(CONFIG_FILE, "w") as f:
            json.dump(self.data, f, indent=2)

    def __getitem__(self, key):
        return self.data[key]

    def __setitem__(self, key, value):
        self.data[key] = value


class PomodoroTimer:
    MODE_WORK = "work"
    MODE_SHORT_BREAK = "short_break"
    MODE_LONG_BREAK = "long_break"

    MODE_LABELS = {
        MODE_WORK: "专注",
        MODE_SHORT_BREAK: "短休息",
        MODE_LONG_BREAK: "长休息",
    }

    def __init__(self, settings: Settings):
        self.settings = settings
        self.mode = self.MODE_WORK
        self.remaining = settings["work"] * 60
        self.running = False
        self.paused = False
        self.session_count = 0
        self.current_session_work_count = 0
        self._elapsed = 0
        self._start_time = None
        self.callbacks = {}

    def on(self, event, cb):
        self.callbacks.setdefault(event, []).append(cb)

    def _emit(self, event, **kwargs):
        for cb in self.callbacks.get(event, []):
            cb(**kwargs)

    @property
    def total(self):
        return self.settings[self.mode] * 60

    def current_mode_label(self):
        return self.MODE_LABELS[self.mode]

    def progress(self):
        if self.total == 0:
            return 0
        return 1 - (self.remaining / self.total)

    def is_active(self):
        return self.running and not self.paused

    def start(self):
        if self.running:
            return
        if not self.paused:
            self.remaining = self.total
            self._elapsed = 0
        self.running = True
        self.paused = False
        self._start_time = time.time()
        self._emit("tick")

    def pause(self):
        if not self.running:
            return
        self._elapsed += time.time() - self._start_time
        self.running = False
        self.paused = True
        self._emit("tick")

    def reset(self):
        self.running = False
        self.paused = False
        self._elapsed = 0
        self._start_time = None
        self.remaining = self.total
        self._emit("tick")

    def tick(self):
        if not self.running:
            return
        total_elapsed = self._elapsed + (time.time() - self._start_time)
        new_remaining = max(0, self.total - total_elapsed)
        if new_remaining <= 0:
            self.remaining = 0
            self.running = False
            self._elapsed = 0
            self._start_time = None
            self._emit("tick")
            self._handle_complete()
            return
        self.remaining = new_remaining
        self._emit("tick")

    def _handle_complete(self):
        if self.mode == self.MODE_WORK:
            self.session_count += 1
            self.current_session_work_count += 1
            if self.current_session_work_count >= self.settings["long_break_interval"]:
                next_mode = self.MODE_LONG_BREAK
                self.current_session_work_count = 0
            else:
                next_mode = self.MODE_SHORT_BREAK
            auto_start = self.settings["auto_start_break"]
        else:
            next_mode = self.MODE_WORK
            auto_start = self.settings["auto_start_work"]

        self._emit("complete", mode=self.mode, count=self.session_count)
        self.switch_mode(next_mode)
        if auto_start:
            self.start()

    def switch_mode(self, mode):
        self.mode = mode
        self.running = False
        self.paused = False
        self._elapsed = 0
        self._start_time = None
        self.remaining = self.settings[mode] * 60
        self._emit("mode_change", mode=mode)

    def time_str(self):
        m = int(self.remaining // 60)
        s = int(self.remaining % 60)
        return f"{m:02d}:{s:02d}"

    def adjust_time(self, delta):
        self.remaining = min(max(self.remaining + delta, 0), 99 * 60)
        if self.running:
            self._elapsed = self.total - self.remaining
            self._start_time = time.time()
        self._emit("tick")


class SettingsWindow:
    def __init__(self, parent, settings, on_save):
        self.win = tk.Toplevel(parent)
        self.win.title("设置")
        self.win.geometry("420x500")
        self.win.resizable(False, False)
        self.win.configure(bg=COLORS["bg"])
        self.win.transient(parent)
        self.win.grab_set()

        self.settings = settings
        self.on_save = on_save
        self.vars = {}

        self._build_ui()
        self._center_on_parent(parent)

    def _center_on_parent(self, parent):
        self.win.update_idletasks()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        px, py = parent.winfo_x(), parent.winfo_y()
        w, h = 420, 500
        x = px + (pw - w) // 2
        y = py + (ph - h) // 2
        self.win.geometry(f"{w}x{h}+{x}+{y}")

    def _build_ui(self):
        container = tk.Frame(self.win, bg=COLORS["bg"], padx=30, pady=20)
        container.pack(fill="both", expand=True)

        title = tk.Label(container, text="⚙ 设置", font=("Microsoft YaHei", 18, "bold"),
                         bg=COLORS["bg"], fg=COLORS["text"])
        title.pack(anchor="w", pady=(0, 20))

        time_frame = tk.Frame(container, bg=COLORS["bg"])
        time_frame.pack(fill="x", pady=(0, 15))

        fields = [
            ("work", "专注时长 (分钟)", 1, 99),
            ("short_break", "短休息 (分钟)", 1, 30),
            ("long_break", "长休息 (分钟)", 1, 60),
            ("long_break_interval", "长休息间隔 (个番茄)", 1, 10),
        ]

        for i, (key, label, minv, maxv) in enumerate(fields):
            row = tk.Frame(time_frame, bg=COLORS["bg"])
            row.pack(fill="x", pady=4)

            lbl = tk.Label(row, text=label, font=("Microsoft YaHei", 11),
                           bg=COLORS["bg"], fg=COLORS["text"], anchor="w", width=20)
            lbl.pack(side="left")

            self.vars[key] = tk.StringVar(value=str(self.settings[key]))
            validate_cmd = self.win.register(lambda v: v.isdigit() if v else True)

            spinner = tk.Spinbox(row, from_=minv, to=maxv, textvariable=self.vars[key],
                                 width=5, font=("Microsoft YaHei", 11),
                                 bg=COLORS["card"], fg=COLORS["text"],
                                 relief="flat", bd=0,
                                 buttonbackground=COLORS["accent2"],
                                 validate="key", validatecommand=(validate_cmd, "%P"))
            spinner.pack(side="right")

        toggle_frame = tk.Frame(container, bg=COLORS["bg"])
        toggle_frame.pack(fill="x", pady=(10, 20))

        toggles = [
            ("auto_start_break", "自动开始休息"),
            ("auto_start_work", "自动开始专注"),
            ("sound_enabled", "完成提示音"),
            ("always_on_top", "窗口置顶"),
        ]

        for key, label in toggles:
            row = tk.Frame(toggle_frame, bg=COLORS["bg"])
            row.pack(fill="x", pady=4)

            self.vars[key] = tk.BooleanVar(value=self.settings[key])
            cb = tk.Checkbutton(row, text=label, variable=self.vars[key],
                                font=("Microsoft YaHei", 11),
                                bg=COLORS["bg"], fg=COLORS["text"],
                                selectcolor=COLORS["card"],
                                activebackground=COLORS["bg"],
                                activeforeground=COLORS["text"])
            cb.pack(anchor="w")

        btn_frame = tk.Frame(container, bg=COLORS["bg"])
        btn_frame.pack(fill="x", pady=(10, 0))

        save_btn = tk.Button(btn_frame, text="保存", command=self._save,
                             font=("Microsoft YaHei", 12, "bold"),
                             bg=COLORS["accent"], fg="white",
                             relief="flat", bd=0, padx=30, pady=8,
                             cursor="hand2")
        save_btn.pack(side="right", padx=(10, 0))

        cancel_btn = tk.Button(btn_frame, text="取消", command=self.win.destroy,
                               font=("Microsoft YaHei", 12),
                               bg=COLORS["accent2"], fg=COLORS["text"],
                               relief="flat", bd=0, padx=20, pady=8,
                               cursor="hand2")
        cancel_btn.pack(side="right")

    def _save(self):
        try:
            self.settings["work"] = max(1, int(self.vars["work"].get()))
            self.settings["short_break"] = max(1, int(self.vars["short_break"].get()))
            self.settings["long_break"] = max(1, int(self.vars["long_break"].get()))
            self.settings["long_break_interval"] = max(1, int(self.vars["long_break_interval"].get()))
            self.settings["auto_start_break"] = self.vars["auto_start_break"].get()
            self.settings["auto_start_work"] = self.vars["auto_start_work"].get()
            self.settings["sound_enabled"] = self.vars["sound_enabled"].get()
            self.settings["always_on_top"] = self.vars["always_on_top"].get()
            self.settings.save()
            self.on_save()
            self.win.destroy()
        except ValueError:
            messagebox.showwarning("输入错误", "请确保所有时间值都是有效的数字。")


class PomodoroApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("番茄钟")
        self.root.configure(bg=COLORS["bg"])

        self.settings = Settings()
        self.timer = PomodoroTimer(self.settings)

        self._setup_window()
        self._build_ui()
        self._bind_events()

        self.timer.on("tick", self._on_tick)
        self.timer.on("complete", self._on_complete)
        self.timer.on("mode_change", self._on_mode_change)

        self._update_clock()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_window(self):
        w, h = 400, 560
        x = (self.root.winfo_screenwidth() - w) // 2
        y = (self.root.winfo_screenheight() - h) // 2
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.resizable(False, False)
        self.root.attributes("-topmost", self.settings["always_on_top"])

    def _build_ui(self):
        main_frame = tk.Frame(self.root, bg=COLORS["bg"])
        main_frame.pack(fill="both", expand=True, padx=24, pady=24)

        top_frame = tk.Frame(main_frame, bg=COLORS["bg"])
        top_frame.pack(fill="x", pady=(0, 5))

        self.mode_label = tk.Label(top_frame, text="专注",
                                   font=("Microsoft YaHei", 13),
                                   bg=COLORS["bg"], fg=COLORS["text_secondary"])
        self.mode_label.pack(side="left")

        self.count_label = tk.Label(top_frame, text="今日: 0 个番茄",
                                    font=("Microsoft YaHei", 10),
                                    bg=COLORS["bg"], fg=COLORS["text_secondary"])
        self.count_label.pack(side="right")

        canvas_size = 320
        cx = cy = canvas_size // 2
        radius = 130

        self.canvas = tk.Canvas(main_frame, width=canvas_size, height=canvas_size,
                                bg=COLORS["bg"], highlightthickness=0)
        self.canvas.pack(pady=(5, 10))

        self.bg_arc = self.canvas.create_arc(
            cx - radius, cy - radius,
            cx + radius, cy + radius,
            start=90, extent=360,
            outline=COLORS["accent2"], width=12, style="arc"
        )

        self.progress_arc = self.canvas.create_arc(
            cx - radius, cy - radius,
            cx + radius, cy + radius,
            start=90, extent=0,
            outline=COLORS["accent"], width=12, style="arc"
        )

        self.time_text = self.canvas.create_text(
            cx, cy - 20,
            text=self.timer.time_str(), fill=COLORS["text"],
            font=("Microsoft YaHei", 52, "bold")
        )

        self.status_text = self.canvas.create_text(
            cx, cy + 35,
            text="点击开始", fill=COLORS["text_secondary"],
            font=("Microsoft YaHei", 13)
        )

        self.canvas.tag_bind(self.time_text, "<Button-1>", lambda e: self._toggle_timer())
        self.canvas.tag_bind(self.status_text, "<Button-1>", lambda e: self._toggle_timer())
        self.canvas.bind("<Button-1>", lambda e: self._toggle_timer())

        btn_frame = tk.Frame(main_frame, bg=COLORS["bg"])
        btn_frame.pack(fill="x", pady=(5, 15))

        self.start_btn = self._create_button(btn_frame, "▶ 开始", self._toggle_timer,
                                             COLORS["success"], expand=True)
        self.start_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

        reset_btn = self._create_button(btn_frame, "↺ 重置", self._reset_timer,
                                        COLORS["accent2"], expand=True)
        reset_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))

        bottom_frame = tk.Frame(main_frame, bg=COLORS["bg"])
        bottom_frame.pack(fill="x")

        mode_frame = tk.Frame(bottom_frame, bg=COLORS["bg"])
        mode_frame.pack(fill="x", pady=(0, 8))

        for mode_key, label in [(PomodoroTimer.MODE_WORK, "专注"), (PomodoroTimer.MODE_SHORT_BREAK, "短休"), (PomodoroTimer.MODE_LONG_BREAK, "长休")]:
            btn = tk.Button(mode_frame, text=label,
                            font=("Microsoft YaHei", 10),
                            bg=COLORS["accent2"], fg=COLORS["text"],
                            relief="flat", bd=0, padx=14, pady=4,
                            cursor="hand2",
                            command=lambda m=mode_key: self._switch_mode(m))
            btn.pack(side="left", padx=3)

        adjust_frame = tk.Frame(bottom_frame, bg=COLORS["bg"])
        adjust_frame.pack(fill="x", pady=(4, 8))

        minus_btn = self._create_adjust_button(adjust_frame, "−1分", lambda: self.timer.adjust_time(-60))
        minus_btn.pack(side="left", padx=(0, 6))

        minus_5_btn = self._create_adjust_button(adjust_frame, "−5分", lambda: self.timer.adjust_time(-300))
        minus_5_btn.pack(side="left", padx=(0, 6))

        plus_btn = self._create_adjust_button(adjust_frame, "+1分", lambda: self.timer.adjust_time(60))
        plus_btn.pack(side="left", padx=(6, 0))

        plus_5_btn = self._create_adjust_button(adjust_frame, "+5分", lambda: self.timer.adjust_time(300))
        plus_5_btn.pack(side="left", padx=(6, 0))

        spacer = tk.Frame(adjust_frame, bg=COLORS["bg"], height=1)
        spacer.pack(side="left", fill="x", expand=True)

        settings_btn = tk.Button(adjust_frame, text="⚙",
                                 font=("Microsoft YaHei", 14),
                                 bg=COLORS["bg"], fg=COLORS["text_secondary"],
                                 relief="flat", bd=0, padx=8, pady=0,
                                 cursor="hand2",
                                 command=self._open_settings)
        settings_btn.pack(side="right")

        self.status_bar = tk.Label(main_frame, text="就绪",
                                   font=("Microsoft YaHei", 9),
                                   bg=COLORS["bg"], fg=COLORS["text_secondary"],
                                   anchor="w")
        self.status_bar.pack(fill="x", pady=(5, 0))

    def _create_button(self, parent, text, cmd, color, expand=False):
        return tk.Button(parent, text=text, command=cmd,
                         font=("Microsoft YaHei", 12, "bold"),
                         bg=color, fg="white",
                         relief="flat", bd=0, padx=20, pady=10,
                         activebackground=color,
                         activeforeground="white",
                         cursor="hand2")

    def _create_adjust_button(self, parent, text, cmd):
        return tk.Button(parent, text=text, command=cmd,
                         font=("Microsoft YaHei", 10),
                         bg=COLORS["card"], fg=COLORS["text_secondary"],
                         relief="flat", bd=0, padx=10, pady=3,
                         activebackground=COLORS["accent2"],
                         activeforeground=COLORS["text"],
                         cursor="hand2")

    def _bind_events(self):
        self.root.bind("<space>", lambda e: self._toggle_timer())
        self.root.bind("<Escape>", lambda e: self._reset_timer())

    def _toggle_timer(self):
        if self.timer.is_active():
            self.timer.pause()
            self.start_btn.configure(text="▶ 继续")
            self._set_status("已暂停")
        else:
            self.timer.start()
            self.start_btn.configure(text="⏸ 暂停")
            self._set_status("计时中...")

    def _reset_timer(self):
        self.timer.reset()
        self.start_btn.configure(text="▶ 开始")
        self._set_status("已重置")

    def _switch_mode(self, mode):
        if self.timer.running:
            self.timer.reset()
        self.timer.switch_mode(mode)
        self.start_btn.configure(text="▶ 开始")

    def _open_settings(self):
        SettingsWindow(self.root, self.settings, self._on_settings_saved)

    def _on_settings_saved(self):
        self.timer.switch_mode(self.timer.mode)
        self.root.attributes("-topmost", self.settings["always_on_top"])
        self._set_status("设置已更新")

    def _on_tick(self):
        self.canvas.itemconfigure(self.time_text, text=self.timer.time_str())

        progress = self.timer.progress()
        extent = 360 * progress
        self.canvas.itemconfigure(self.progress_arc, extent=extent)

        self.mode_label.configure(text=self.timer.current_mode_label())

        if self.timer.is_active():
            self.canvas.itemconfigure(self.status_text, text="进行中")
        elif self.timer.paused:
            self.canvas.itemconfigure(self.status_text, text="已暂停")
        else:
            self.canvas.itemconfigure(self.status_text, text="准备就绪")

    def _on_complete(self, mode, count):
        self.count_label.configure(text=f"今日: {count} 个番茄")
        if self.settings["sound_enabled"]:
            self._play_sound()
        self._show_notification(mode)
        self.start_btn.configure(text="▶ 开始")
        self._set_status(f"{self.timer.current_mode_label()}时间到！")
        self.canvas.itemconfigure(self.status_text, text="时间到！")
        self._flash_window()

    def _on_mode_change(self, mode):
        self._on_tick()

    def _play_sound(self):
        def _play():
            try:
                if _IS_WINDOWS:
                    import winsound
                    for _ in range(3):
                        winsound.Beep(880, 200)
                        time.sleep(0.15)
            except Exception:
                pass
        Thread(target=_play, daemon=True).start()

    def _show_notification(self, mode):
        label = PomodoroTimer.MODE_LABELS.get(mode, "")
        def notify():
            try:
                if _IS_WINDOWS:
                    from ctypes import windll
                    msg = f"{label}时间到！"
                    windll.user32.MessageBoxW(0, msg, "🍅 番茄钟", 0x40 | 0x1000)
            except Exception:
                pass
        Thread(target=notify, daemon=True).start()

    def _flash_window(self):
        try:
            if _IS_WINDOWS:
                from ctypes import windll
                hwnd = windll.user32.GetForegroundWindow()
                windll.user32.FlashWindow(hwnd, True)
        except Exception:
            pass

    def _set_status(self, msg):
        self.status_bar.configure(text=msg)

    def _update_clock(self):
        self.timer.tick()
        self.root.after(200, self._update_clock)

    def _on_close(self):
        if self.timer.is_active() or self.timer.paused:
            if not messagebox.askokcancel("退出", "计时器正在运行，确定要退出吗？"):
                return
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = PomodoroApp()
    app.run()
