"""
Artale 7分鐘施法計時器 v11
- 滑鼠移到左側邊緣 → 面板顯示在左邊
- 滑鼠移到右側邊緣 → 面板顯示在右邊
- 透明度 + 大小 左右並排（不再上下）
- 大小改為5段按鈕：1=50% 2=62% 3=75% 4=90% 5=105%
- GetAsyncKeyState 全域按鍵偵測
"""

import tkinter as tk
import threading
import time
import ctypes
import sys

TOTAL         = 7 * 60
DEFAULT_ALPHA = 0.85
BASE_RING     = 150

BG        = "#14141C"
FG        = "#FFFFFF"
FG2       = "#888899"
GREEN     = "#1D9E75"
ORANGE    = "#EF9F27"
RED       = "#E24B4A"
BTN_BG    = "#22222E"
BTN_HOVER = "#2E2E3E"

PANEL_BG     = "#1A1A26"
PANEL_BORDER = "#2A2A3E"
EDGE_ZONE    = 14

SIZE_STEPS   = [0.50, 0.62, 0.75, 0.90, 1.05]
SIZE_LABELS  = ["1  50%", "2  62%", "3  75%", "4  90%", "5  105%"]
SIZE_DEFAULT = 2

VK_MAP = {
    "f":0x46,"g":0x47,"h":0x48,"r":0x52,"t":0x54,"v":0x56,
    "z":0x5A,"x":0x58,"c":0x43,"q":0x51,"e":0x45,"b":0x42,
    "a":0x41,"s":0x53,"d":0x44,"w":0x57,"y":0x59,
    "1":0x31,"2":0x32,"3":0x33,"4":0x34,"5":0x35,
    "f1":0x70,"f2":0x71,"f3":0x72,"f4":0x73,
    "f5":0x74,"f6":0x75,"f7":0x76,"f8":0x77,
    "insert":0x2D,"delete":0x2E,"home":0x24,
    "end":0x23,"pageup":0x21,"pagedown":0x22,
}

user32 = ctypes.windll.user32

def get_vk(k):
    k = k.strip().lower()
    if k in VK_MAP: return VK_MAP[k]
    if len(k)==1 and k.isalpha(): return ord(k.upper())
    if len(k)==1 and k.isdigit(): return ord(k)
    return None

def is_pressed(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


class FloatingTimer:
    def __init__(self):
        self.root = tk.Tk()
        self.root.configure(bg=BG)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", DEFAULT_ALPHA)
        self.root.overrideredirect(True)
        self.root.resizable(False, False)

        try:
            from ctypes import byref, sizeof, c_int
            hwnd = user32.GetParent(self.root.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 33, byref(c_int(2)), sizeof(c_int))
        except Exception:
            pass

        self.remaining = TOTAL
        self.running   = False
        self.interval  = None
        self._drag_x = self._drag_y = 0

        self.watch_enabled  = False
        self.watch_vk       = VK_MAP["f"]
        self.watch_key_name = "F"
        self.watch_thread   = None
        self._prev_pressed  = False
        self._cooldown      = False

        self._size_idx = SIZE_DEFAULT
        self._scale    = SIZE_STEPS[SIZE_DEFAULT]
        self._ring_px  = BASE_RING

        self._panel_visible = False
        self._panel_after   = None
        self._panel_side    = "left"

        self._build_ui()
        self._build_side_panel()

        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        self.root.geometry(f"+{sw - 260}+40")
        self.root.update_idletasks()
        self._apply_scale(self._scale)

        self.root.bind("<Motion>", self._on_motion)
        self.root.bind("<Leave>",  self._on_leave_root)
        self.root.mainloop()

    def _build_ui(self):
        r = self.root

        bar = tk.Frame(r, bg="#0E0E16", height=26, cursor="fleur")
        bar.pack(fill="x")
        bar.pack_propagate(False)
        bar.bind("<ButtonPress-1>", self._drag_start)
        bar.bind("<B1-Motion>",     self._drag_motion)
        bar.bind("<Motion>",        self._on_motion)

        tk.Label(bar, text="Artale 施法計時器 v11",
                 bg="#0E0E16", fg=FG2, font=("Arial", 9)
                 ).place(relx=0.5, rely=0.5, anchor="center")

        cl = tk.Label(bar, text="✕", bg="#0E0E16", fg="#555566",
                      font=("Arial", 10), cursor="hand2", padx=8)
        cl.place(relx=1.0, rely=0.5, anchor="e")
        cl.bind("<Button-1>", lambda e: self._on_close())
        cl.bind("<Enter>",    lambda e: cl.config(fg=RED))
        cl.bind("<Leave>",    lambda e: cl.config(fg="#555566"))

        sf = tk.Frame(r, bg=BG)
        sf.pack(pady=(8, 0))
        sf.bind("<Motion>", self._on_motion)
        self.dot_cv = tk.Canvas(sf, width=8, height=8, bg=BG, highlightthickness=0)
        self.dot_cv.pack(side="left", padx=(0, 5))
        self.dot = self.dot_cv.create_oval(1,1,7,7, fill="#333344", outline="")
        self.status_lbl = tk.Label(sf, text="準備就緒",
                                    bg=BG, fg=FG2, font=("Arial", 10))
        self.status_lbl.pack(side="left")

        self.cv = tk.Canvas(r, width=BASE_RING, height=BASE_RING,
                             bg=BG, highlightthickness=0)
        self.cv.pack(pady=(6, 2))
        self.cv.bind("<Motion>", self._on_motion)
        self._draw_ring(BASE_RING)
        self._update_ring()

        bf = tk.Frame(r, bg=BG)
        bf.pack(pady=(2, 0))
        bf.bind("<Motion>", self._on_motion)
        self.btn_pause = self._btn(bf, "⏸ 暫停", self._handle_pause)
        self.btn_pause.pack(side="left", padx=4)
        self.btn_pause.pack_forget()

        tk.Frame(r, bg="#222233", height=1).pack(fill="x", padx=10, pady=(10, 0))

        kf = tk.Frame(r, bg=BG)
        kf.pack(pady=(8, 0), padx=12, fill="x")
        kf.bind("<Motion>", self._on_motion)
        tk.Label(kf, text="按鍵自動觸發", bg=BG, fg=FG2,
                 font=("Arial", 9, "bold")).pack(anchor="w")
        tk.Label(kf, text="在遊戲裡按下指定鍵，計時器自動重新倒數",
                 bg=BG, fg="#555566", font=("Arial", 8),
                 wraplength=200, justify="left").pack(anchor="w", pady=(1,4))

        krow = tk.Frame(kf, bg=BG)
        krow.pack(fill="x")
        krow.bind("<Motion>", self._on_motion)
        tk.Label(krow, text="監聽：", bg=BG, fg=FG2,
                 font=("Arial", 9)).pack(side="left")
        self.key_var = tk.StringVar(value="f")
        tk.Entry(krow, textvariable=self.key_var, width=4,
                 font=("Arial", 11, "bold"), bg="#22222E", fg=ORANGE,
                 insertbackground=FG, relief="flat", justify="center"
                 ).pack(side="left", padx=(4,8))
        self.btn_watch = self._btn(krow, "▶ 啟動", self._toggle_watch,
                                    bg="#1A1A0A", fg=ORANGE)
        self.btn_watch.pack(side="left")

        self.watch_lbl = tk.Label(r, text="", bg=BG, fg=FG2,
                                   font=("Arial", 8), wraplength=210)
        self.watch_lbl.pack(pady=(4, 8))
        self.watch_lbl.bind("<Motion>", self._on_motion)

    def _build_side_panel(self):
        self.panel = tk.Toplevel(self.root)
        self.panel.overrideredirect(True)
        self.panel.attributes("-topmost", True)
        self.panel.configure(bg=PANEL_BORDER)
        self.panel.withdraw()

        inner = tk.Frame(self.panel, bg=PANEL_BG, padx=10, pady=8)
        inner.pack(padx=1, pady=1, fill="both", expand=True)

        tk.Label(inner, text="⚙ 設定", bg=PANEL_BG, fg=FG2,
                 font=("Arial", 9, "bold")).pack(anchor="center", pady=(0,4))
        tk.Frame(inner, bg=PANEL_BORDER, height=1).pack(fill="x", pady=(0,8))

        cols = tk.Frame(inner, bg=PANEL_BG)
        cols.pack(fill="x")

        # 左欄：透明度
        alpha_col = tk.Frame(cols, bg=PANEL_BG)
        alpha_col.pack(side="left", anchor="n", padx=(0,6))
        tk.Label(alpha_col, text="透明", bg=PANEL_BG, fg=FG2,
                 font=("Arial", 8)).pack()
        self.alpha_lbl = tk.Label(alpha_col, text="85%", bg=PANEL_BG, fg=ORANGE,
                                   font=("Arial", 8, "bold"))
        self.alpha_lbl.pack()
        self.alpha_var = tk.DoubleVar(value=DEFAULT_ALPHA)
        tk.Scale(alpha_col, from_=1.0, to=0.1, resolution=0.01,
                 orient="vertical", variable=self.alpha_var, length=120,
                 bg=PANEL_BG, fg=FG2, troughcolor="#22222E",
                 activebackground=ORANGE, highlightthickness=0,
                 showvalue=False, sliderlength=14,
                 command=self._on_alpha).pack(pady=(2,0))

        tk.Frame(cols, bg=PANEL_BORDER, width=1).pack(side="left", fill="y", padx=4)

        # 右欄：大小5段拉桿（0=50% 1=62% 2=75% 3=90% 4=105%）
        size_col = tk.Frame(cols, bg=PANEL_BG)
        size_col.pack(side="left", anchor="n")
        tk.Label(size_col, text="大小", bg=PANEL_BG, fg=FG2,
                 font=("Arial", 8)).pack()
        self.size_lbl = tk.Label(size_col,
                                  text=f"{int(SIZE_STEPS[SIZE_DEFAULT]*100)}%",
                                  bg=PANEL_BG, fg=ORANGE,
                                  font=("Arial", 8, "bold"))
        self.size_lbl.pack()
        self.size_var = tk.IntVar(value=SIZE_DEFAULT)
        tk.Scale(size_col, from_=4, to=0, resolution=1,
                 orient="vertical", variable=self.size_var, length=120,
                 bg=PANEL_BG, fg=FG2, troughcolor="#22222E",
                 activebackground=ORANGE, highlightthickness=0,
                 showvalue=False, sliderlength=14, tickinterval=0,
                 command=self._on_size_slider).pack(pady=(2,0))

        self.panel.bind("<Enter>", self._on_enter_panel)
        self.panel.bind("<Leave>", self._on_leave_panel)
        self._bind_panel_widgets(self.panel)

    def _bind_panel_widgets(self, widget):
        widget.bind("<Enter>", self._on_enter_panel)
        widget.bind("<Leave>", self._on_leave_panel)
        for child in widget.winfo_children():
            self._bind_panel_widgets(child)

    def _show_panel(self, side):
        if self._panel_after:
            self.root.after_cancel(self._panel_after)
            self._panel_after = None
        self._panel_side    = side
        self._panel_visible = True
        self._reposition_panel()
        self.panel.deiconify()
        self.panel.lift()

    def _hide_panel(self, delay=300):
        if self._panel_after:
            self.root.after_cancel(self._panel_after)
        self._panel_after = self.root.after(delay, self._do_hide)

    def _do_hide(self):
        self._panel_after   = None
        self._panel_visible = False
        self.panel.withdraw()

    def _reposition_panel(self):
        self.root.update_idletasks()
        rx = self.root.winfo_x()
        ry = self.root.winfo_y()
        rw = self.root.winfo_width()
        rh = self.root.winfo_height()
        self.panel.update_idletasks()
        pw = self.panel.winfo_reqwidth()
        ph = self.panel.winfo_reqheight()
        py = ry + max(0, (rh - ph) // 2)
        px = (rx + rw + 4) if self._panel_side == "right" else (rx - pw - 4)
        self.panel.geometry(f"{pw}x{ph}+{px}+{py}")

    def _on_motion(self, e):
        rw = self.root.winfo_width()
        mx = self.root.winfo_pointerx() - self.root.winfo_x()
        if mx <= EDGE_ZONE:
            self._show_panel("left")
        elif mx >= rw - EDGE_ZONE:
            self._show_panel("right")
        else:
            if not self._cursor_on_panel():
                self._hide_panel()

    def _on_leave_root(self, e):
        if not self._cursor_on_panel():
            self._hide_panel()

    def _on_enter_panel(self, e):
        if self._panel_after:
            self.root.after_cancel(self._panel_after)
            self._panel_after = None

    def _on_leave_panel(self, e):
        self._hide_panel(delay=200)

    def _cursor_on_panel(self):
        try:
            px = self.panel.winfo_x()
            py = self.panel.winfo_y()
            pw = self.panel.winfo_width()
            ph = self.panel.winfo_height()
            mx = self.root.winfo_pointerx()
            my = self.root.winfo_pointery()
            return px <= mx <= px+pw and py <= my <= py+ph
        except Exception:
            return False

    def _on_alpha(self, val):
        a = round(float(val), 2)
        self.root.attributes("-alpha", a)
        self.alpha_lbl.config(text=f"{int(a*100)}%")

    def _on_size_slider(self, val):
        idx = int(float(val))
        self._size_idx = idx
        self._apply_scale(SIZE_STEPS[idx])

    def _apply_scale(self, s):
        self._scale = s
        self.size_lbl.config(text=f"{int(s*100)}%")
        px = max(60, int(BASE_RING * s))
        self._ring_px = px
        self.cv.config(width=px, height=px)
        self._draw_ring(px)
        self._update_ring()
        new_w = max(160, int(240 * s))
        new_h = max(260, int(420 * s))
        x = self.root.winfo_x()
        y = self.root.winfo_y()
        self.root.geometry(f"{new_w}x{new_h}+{x}+{y}")
        if self._panel_visible:
            self._reposition_panel()

    def _draw_ring(self, px):
        self.cv.delete("all")
        cx = cy = px // 2
        rad    = int(px * 0.38)
        stroke = max(3, int(px * 0.048))
        self.cv.create_oval(cx-rad, cy-rad, cx+rad, cy+rad,
                             outline="#222233", width=stroke)
        self.arc = self.cv.create_arc(
            cx-rad, cy-rad, cx+rad, cy+rad,
            start=90, extent=360, outline=GREEN,
            width=stroke, style="arc")
        fs = max(12, int(px * 0.175))
        self.time_txt = self.cv.create_text(
            cx, cy, text=self._fmt(self.remaining),
            font=("Arial", fs, "bold"), fill=FG)

    def _fmt(self, s):
        return f"{s//60}:{s%60:02d}"

    def _ring_color(self):
        if self.remaining <= 30: return RED
        if self.remaining <= 60: return ORANGE
        return GREEN

    def _update_ring(self):
        try:
            pct = self.remaining / TOTAL
            self.cv.itemconfig(self.arc,      extent=360*pct, outline=self._ring_color())
            self.cv.itemconfig(self.time_txt, text=self._fmt(self.remaining))
        except Exception:
            pass

    def _set_status(self, state):
        cfg = {
            "idle":    ("#333344", "準備就緒"),
            "running": (GREEN,     "計時中"),
            "done":    (RED,       "時間到！立刻施法！"),
            "trigger": (ORANGE,    "偵測到施法"),
        }
        c, t = cfg.get(state, ("#333344",""))
        self.dot_cv.itemconfig(self.dot, fill=c)
        self.status_lbl.config(text=t)

    def _btn(self, parent, text, cmd, bg=BTN_BG, fg=FG):
        b = tk.Label(parent, text=text, bg=bg, fg=fg,
                     font=("Arial", 10), padx=10, pady=4,
                     relief="flat", cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        b.bind("<Enter>",    lambda e: b.config(bg=BTN_HOVER if bg==BTN_BG else bg))
        b.bind("<Leave>",    lambda e: b.config(bg=bg))
        b.bind("<Motion>",   self._on_motion)
        return b

    def _tick(self):
        if not self.running: return
        if self.remaining <= 0:
            self.remaining = 0
            self.running   = False
            self._update_ring()
            self._set_status("done")
            self.btn_pause.pack_forget()
            return
        self.remaining -= 1
        self._update_ring()
        self.interval = self.root.after(1000, self._tick)

    def _start_count(self):
        if self.interval:
            self.root.after_cancel(self.interval)
            self.interval = None
        self.remaining = TOTAL
        self.running   = True
        self._update_ring()
        self._set_status("running")
        self.btn_pause.pack_forget()
        self.btn_pause.pack(side="left", padx=4)
        self.interval = self.root.after(1000, self._tick)

    def _handle_pause(self):
        if self.interval:
            self.root.after_cancel(self.interval)
            self.interval = None
        self.running = False
        self._set_status("idle")
        self.btn_pause.pack_forget()

    def _handle_reset(self):
        if self.interval:
            self.root.after_cancel(self.interval)
            self.interval = None
        self.running   = False
        self.remaining = TOTAL
        self._update_ring()
        self._set_status("idle")
        self.btn_pause.pack_forget()

    def _toggle_watch(self):
        if self.watch_enabled:
            self.watch_enabled = False
            self.btn_watch.config(text="▶ 啟動", fg=ORANGE)
            self.watch_lbl.config(text="監聽已停止", fg=FG2)
        else:
            vk = get_vk(self.key_var.get())
            if vk is None:
                self.watch_lbl.config(text="不認識的按鍵，請重新輸入", fg=RED)
                return
            self.watch_vk       = vk
            self.watch_key_name = self.key_var.get().strip().upper()
            self.watch_enabled  = True
            self._prev_pressed  = False
            self._cooldown      = False
            self.btn_watch.config(text="⏹ 停止", fg=RED)
            self.watch_lbl.config(
                text=f"監聽中  按 [{self.watch_key_name}] 自動重新倒數", fg=GREEN)
            threading.Thread(target=self._watch_loop, daemon=True).start()

    def _watch_loop(self):
        while self.watch_enabled:
            try:
                now = is_pressed(self.watch_vk)
                if now and not self._prev_pressed and not self._cooldown:
                    self._cooldown = True
                    self.root.after(0, self._on_key_triggered)
                if not now and self._cooldown:
                    self._cooldown = False
                self._prev_pressed = now
            except Exception:
                pass
            time.sleep(0.05)

    def _on_key_triggered(self):
        self._set_status("trigger")
        self.watch_lbl.config(
            text=f"⚡ [{self.watch_key_name}] → 重新倒數！", fg=ORANGE)
        self._start_count()
        self.root.after(1500, lambda: self.watch_lbl.config(
            text=f"監聽中  按 [{self.watch_key_name}] 自動重新倒數",
            fg=GREEN) if self.watch_enabled else None)

    def _drag_start(self, e):
        self._drag_x = e.x_root - self.root.winfo_x()
        self._drag_y = e.y_root - self.root.winfo_y()

    def _drag_motion(self, e):
        self.root.geometry(f"+{e.x_root-self._drag_x}+{e.y_root-self._drag_y}")
        if self._panel_visible:
            self._reposition_panel()

    def _on_close(self):
        self.watch_enabled = False
        self.root.destroy()


if __name__ == "__main__":
    if sys.platform != "win32":
        input("此程式只支援 Windows")
        sys.exit(1)
    FloatingTimer()
