"""
Twm3 - Users
Username lookup across social platforms. Dark UI built with customtkinter.
Needs next to this file: engine.py, tools.py, data.json (+ optional icon.ico and icons/ folder).
"""
import base64
import csv
import io
import json
import os
import queue
import re
import secrets
import string
import sys
import threading
import tkinter as tk
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import tools
from engine import check_site

APP_NAME = "Twm3 - Users"
VERSION = "1.0.0"
FONT = "Segoe UI"
DEFAULT_THREADS = 10

# ---- palette (black theme, one accent colour) ----
BG = "#08090c"
CARD = "#10121a"
CARD_HI = "#171b27"
BORDER = "#232838"
TEXT = "#e6e8ee"
MUTED = "#7d8599"
ACCENT = "#2f81f7"
GREEN = "#2ecc71"
RED = "#ef4444"
AMBER = "#f59e0b"

# ---- pinned platforms, shown first, in this order ----
# To pin another platform, add one more line to SOCIAL or WORK.
SOCIAL = [
    dict(key="Facebook",  aliases=["facebook"],                     color="#1877F2", glyph="f",    fallback="https://www.facebook.com/{}"),
    dict(key="Instagram", aliases=["instagram"],                    color="#E1306C", glyph="IG",   fallback="https://www.instagram.com/{}/"),
    dict(key="Telegram",  aliases=["telegram"],                     color="#26A5E4", glyph="TG",   fallback="https://t.me/{}"),
    dict(key="TikTok",    aliases=["tiktok"],                       color="#161823", glyph="TT",   fallback="https://www.tiktok.com/@{}"),
    dict(key="X",         aliases=["x", "twitter", "x (twitter)"],  color="#1d2026", glyph="X",    fallback="https://x.com/{}"),
    dict(key="YouTube",   aliases=["youtube"],                      color="#FF0000", glyph="play", fallback="https://www.youtube.com/@{}"),
    dict(key="Snapchat",  aliases=["snapchat"],                     color="#FFFC00", glyph="SC",   fallback="https://www.snapchat.com/add/{}", fg="#111111"),
]
WORK = [
    dict(key="LinkedIn",  aliases=["linkedin"],                     color="#0A66C2", glyph="in",   fallback="https://www.linkedin.com/in/{}"),
    dict(key="GitHub",    aliases=["github"],                       color="#21262d", glyph="GH",   fallback="https://github.com/{}"),
]
ALL_PINNED = SOCIAL + WORK
SOCIAL_KEYS = {p["key"] for p in SOCIAL}
WORK_KEYS = {p["key"] for p in WORK}
DARK_ICONS = {"X", "TikTok", "GitHub"}     # black logos that vanish on a black UI

# ---- About window links ----
LINKS = [
    ("YouTube",  "https://www.youtube.com/@twm3",        "YouTube"),
    ("Telegram", "https://t.me/teamworkm3",              "Telegram"),
    ("TikTok",   "https://www.tiktok.com/@twm3_3",       "TikTok"),
    ("Facebook", "https://www.facebook.com/teamworkm3",  "Facebook"),
    ("Website",  "https://www.twm3.org",                 None),
]
CONTACT_URL = "https://t.me/mo_hussien_20"

STATUS = {
    "waiting":   ("Waiting",                      MUTED),
    "checking":  ("Checking...",                  MUTED),
    "found":     ("Found",                        GREEN),
    "not found": ("Not found",                    MUTED),
    "invalid":   ("Invalid username format",      MUTED),
    "error":     ("Blocked / unverified",         AMBER),
    "manual":    ("Not checked - open to verify", AMBER),
}


def resource_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def random_username(n=12):
    return "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(n))


def short_url(url):
    return re.sub(r"^https?://(www\.)?", "", url)


# ---------------------------------------------------------------- icons
def _font(px):
    for f in ("arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=px)
    except TypeError:
        return ImageFont.load_default()


def make_badge(color, glyph, size=96, fg="white"):
    s = size * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=s // 4, fill=color, outline="#2a2f3d", width=3)
    if glyph == "play":
        d.polygon([(s * .39, s * .30), (s * .39, s * .70), (s * .72, s * .50)], fill=fg)
    else:
        px = int(s * (0.55 if len(glyph) == 1 else 0.38))
        try:
            d.text((s / 2, s / 2), glyph, font=_font(px), fill=fg, anchor="mm")
        except Exception:
            d.text((s * .3, s * .3), glyph, fill=fg)
    return img.resize((size, size), Image.LANCZOS)


def add_outline(img, color="#6b7694", width=4):
    """Adds a thin light ring that follows the logo's shape."""
    big = Image.new("RGBA", (img.width + 2 * width, img.height + 2 * width), (0, 0, 0, 0))
    big.paste(img, (width, width))
    grown = big.getchannel("A").filter(ImageFilter.MaxFilter(2 * width + 1))
    out = Image.new("RGBA", big.size, (0, 0, 0, 0))
    out.paste(Image.new("RGBA", big.size, color), (0, 0), grown)
    out.alpha_composite(big)
    return out


def load_icon_pil(p):
    """icons/<key or alias>.png if present, otherwise a generated badge."""
    img = None
    for n in [p["key"].lower()] + p["aliases"]:
        cand = resource_path(os.path.join("icons", n + ".png"))
        if os.path.exists(cand):
            try:
                img = Image.open(cand).convert("RGBA")
                break
            except Exception:
                img = None
    if img is None:
        img = make_badge(p["color"], p["glyph"], 96, p.get("fg", "white"))
    if p["key"] in DARK_ICONS:
        img = add_outline(img)
    return img


def pil_to_uri(img):
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def flash_taskbar(window):
    """Flashes the taskbar button until the window is brought to the front (Windows only)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class FLASHWINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND),
                        ("dwFlags", wintypes.DWORD), ("uCount", wintypes.UINT),
                        ("dwTimeout", wintypes.DWORD)]

        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x3 | 0xC, 5, 0)   # ALL | TIMERNOFG
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    except Exception:
        pass


# ---------------------------------------------------------------- app
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(APP_NAME)
        self.geometry("960x780")
        self.minsize(900, 620)
        self.configure(fg_color=BG)

        cfg = tools.load_json(tools.CONFIG_FILE, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.proxy = str(self.cfg.get("proxy", "") or "")
        self.sound_on = bool(self.cfg.get("sound", True))

        self._icon_path = None
        self._set_icon()

        self.sites = self._load_sites()
        self.q = queue.Queue()
        self.stop_evt = threading.Event()
        self.running = False
        self.username = ""
        self.scan_time = ""
        self.variants = []
        self.total = self.done = 0
        self.results = {}          # key -> {"status", "url"}
        self.other_rows = []
        self.var_rows = []
        self.pinned_rows = {}
        self._about_win = self._hist_win = self._set_win = None

        lower = {n.lower(): n for n in self.sites}
        self.site_to_pinned = {}   # data.json site name -> pinned key
        self.pinned_site = {}      # pinned key -> data.json site name
        for p in ALL_PINNED:
            for a in p["aliases"]:
                if a in lower:
                    self.site_to_pinned[lower[a]] = p["key"]
                    self.pinned_site[p["key"]] = lower[a]
                    break
        self.pinned_in_data = set(self.pinned_site)

        self.icons, self.icon_uri = {}, {}
        for p in ALL_PINNED:
            pil = load_icon_pil(p)
            self.icons[p["key"]] = ctk.CTkImage(light_image=pil, dark_image=pil, size=(36, 36))
            self.icon_uri[p["key"]] = pil_to_uri(pil.resize((72, 72), Image.LANCZOS))
        badge = make_badge("#1b2030", "#", 96)
        self.other_icon = ctk.CTkImage(light_image=badge, dark_image=badge, size=(36, 36))
        web = make_badge(ACCENT, "TW", 96)
        self.web_icon = ctk.CTkImage(light_image=web, dark_image=web, size=(36, 36))

        self._build_ui()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        for seq in ("<Control-e>", "<Control-E>"):
            self.bind(seq, lambda e: self.export())
        for seq in ("<Control-h>", "<Control-H>"):
            self.bind(seq, lambda e: self.open_history())
        self.bind("<Escape>", lambda e: self.stop() if self.running else None)
        self.after(80, self._poll)

    # ---- setup helpers
    def _set_icon(self):
        for name in ("icon.ico", "icon.icon"):
            path = resource_path(name)
            if os.path.exists(path):
                self._icon_path = path
                # customtkinter resets the icon shortly after start-up, so set it again later
                self.after(250, lambda p=path: self._apply_icon(self, p))
                break

    @staticmethod
    def _apply_icon(win, path):
        try:
            win.iconbitmap(path)
        except Exception:
            pass

    def _load_sites(self):
        try:
            with open(resource_path("data.json"), encoding="utf-8") as f:
                sites = json.load(f)
            sites.pop("$schema", None)
            return sites
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Could not load data.json:\n{e}")
            sys.exit(1)

    def _save_config(self):
        tools.save_json(tools.CONFIG_FILE, {
            "threads": int(self.threads.get()),
            "adult": bool(self.adult.get()),
            "variations": bool(self.var_sw.get()),
            "proxy": self.proxy,
            "sound": self.sound_on,
            "last_user": self.entry.get().strip().lstrip("@"),
        })

    def _on_close(self):
        self._save_config()
        self.destroy()

    @staticmethod
    def _alive(win):
        try:
            return win is not None and bool(win.winfo_exists())
        except Exception:
            return False

    def _top(self, title, w, h):
        win = ctk.CTkToplevel(self)
        win.title(title)
        win.configure(fg_color=BG)
        x = self.winfo_x() + max((self.winfo_width() - w) // 2, 0)
        y = self.winfo_y() + max((self.winfo_height() - h) // 3, 0)
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.resizable(False, False)
        win.transient(self)
        win.bind("<Escape>", lambda e: win.destroy())
        if self._icon_path:
            win.after(250, lambda: self._apply_icon(win, self._icon_path))
        win.after(120, win.lift)
        return win

    # ---- main UI (every widget gets an explicit background so no "boxes" show behind text)
    def _section(self, text, top=14):
        ctk.CTkLabel(self.scroll, text=text, text_color=MUTED, fg_color=BG,
                     font=ctk.CTkFont(FONT, 11, "bold")).pack(anchor="w", pady=(top, 2))

    def _small_btn(self, parent, text, cmd, width=84):
        return ctk.CTkButton(parent, text=text, width=width, height=32, fg_color=CARD_HI,
                             hover_color="#202638", border_width=1, border_color=BORDER,
                             text_color=TEXT, command=cmd)

    def _build_ui(self):
        wrap = ctk.CTkFrame(self, fg_color=BG)
        wrap.pack(fill="both", expand=True, padx=24, pady=(20, 10))

        # header
        head = ctk.CTkFrame(wrap, fg_color=BG)
        head.pack(fill="x")
        left = ctk.CTkFrame(head, fg_color=BG)
        left.pack(side="left")
        ctk.CTkLabel(left, text=APP_NAME, font=ctk.CTkFont(FONT, 26, "bold"),
                     text_color=TEXT, fg_color=BG).pack(anchor="w")
        ctk.CTkLabel(left, text=f"Username lookup  |  {len(self.sites)} platforms loaded",
                     font=ctk.CTkFont(FONT, 12), text_color=MUTED, fg_color=BG).pack(anchor="w", pady=(0, 14))
        right = ctk.CTkFrame(head, fg_color=BG)
        right.pack(side="right", anchor="n")
        for text, cmd in (("History", self.open_history), ("Settings", self.open_settings),
                          ("About", self.open_about)):
            self._small_btn(right, text, cmd).pack(side="left", padx=(8, 0))

        # search card
        card = ctk.CTkFrame(wrap, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDER)
        card.pack(fill="x")
        row = ctk.CTkFrame(card, fg_color=CARD)
        row.pack(fill="x", padx=16, pady=(16, 8))
        self.entry = ctk.CTkEntry(row, placeholder_text="Enter a username (without @)",
                                  height=42, fg_color="#0c0e14", border_color=BORDER,
                                  text_color=TEXT, font=ctk.CTkFont(FONT, 14))
        self.entry.pack(side="left", fill="x", expand=True)
        last = str(self.cfg.get("last_user", "") or "")
        if last:
            self.entry.insert(0, last)
        self.entry.bind("<Return>", lambda e: self.start())
        self.search_btn = ctk.CTkButton(row, text="Search", width=110, height=42, fg_color=ACCENT,
                                        hover_color="#1f6fe0", font=ctk.CTkFont(FONT, 14, "bold"),
                                        command=self.start)
        self.search_btn.pack(side="left", padx=(10, 0))
        self.stop_btn = ctk.CTkButton(row, text="Stop", width=80, height=42, fg_color=CARD_HI,
                                      hover_color="#2a1618", text_color=RED, state="disabled",
                                      border_width=1, border_color=BORDER, command=self.stop)
        self.stop_btn.pack(side="left", padx=(8, 0))

        opts = ctk.CTkFrame(card, fg_color=CARD)
        opts.pack(fill="x", padx=16, pady=(0, 14))
        self.adult = ctk.CTkSwitch(opts, text="Adult sites", text_color=MUTED, progress_color=ACCENT,
                                   font=ctk.CTkFont(FONT, 12), bg_color=CARD)
        self.adult.pack(side="left")
        if self.cfg.get("adult"):
            self.adult.select()
        self.var_sw = ctk.CTkSwitch(opts, text="Try variations", text_color=MUTED, progress_color=ACCENT,
                                    font=ctk.CTkFont(FONT, 12), bg_color=CARD)
        self.var_sw.pack(side="left", padx=(18, 0))
        if self.cfg.get("variations"):
            self.var_sw.select()
        ctk.CTkLabel(opts, text="Threads", text_color=MUTED, fg_color=CARD,
                     font=ctk.CTkFont(FONT, 12)).pack(side="left", padx=(24, 6))
        thr = self.cfg.get("threads", DEFAULT_THREADS)
        thr = thr if isinstance(thr, int) and 5 <= thr <= 50 else DEFAULT_THREADS
        self.threads = ctk.CTkSlider(opts, from_=5, to=50, number_of_steps=45, width=130,
                                     progress_color=ACCENT, button_color=ACCENT, bg_color=CARD,
                                     command=lambda v: self.thr_lbl.configure(text=str(int(v))))
        self.threads.set(thr)
        self.threads.pack(side="left")
        self.thr_lbl = ctk.CTkLabel(opts, text=str(thr), width=28, text_color=TEXT,
                                    fg_color=CARD, font=ctk.CTkFont(FONT, 12))
        self.thr_lbl.pack(side="left", padx=(6, 0))
        self.export_btn = ctk.CTkButton(opts, text="Export", width=90, height=30, fg_color=CARD_HI,
                                        hover_color="#202638", border_width=1, border_color=BORDER,
                                        command=self.export)
        self.export_btn.pack(side="right")

        # progress
        prog = ctk.CTkFrame(wrap, fg_color=BG)
        prog.pack(fill="x", pady=(12, 6))
        self.bar = ctk.CTkProgressBar(prog, height=6, progress_color=ACCENT, fg_color=CARD_HI, bg_color=BG)
        self.bar.set(0)
        self.bar.pack(fill="x")
        self.status_lbl = ctk.CTkLabel(prog, text="Ready  |  Ctrl+E export  |  Ctrl+H history  |  Esc stop",
                                       text_color=MUTED, fg_color=BG, font=ctk.CTkFont(FONT, 12))
        self.status_lbl.pack(anchor="w", pady=(6, 0))

        # results
        self.scroll = ctk.CTkScrollableFrame(wrap, fg_color=BG, scrollbar_button_color=BORDER,
                                             scrollbar_button_hover_color=MUTED)
        self.scroll.pack(fill="both", expand=True)

        self._section("SOCIAL MEDIA", top=4)
        for p in SOCIAL:
            self._add_pinned(p)
        self._section("WORK", top=16)
        for p in WORK:
            self._add_pinned(p)

        # variations section (hidden until a scan with "Try variations")
        self.var_hdr = ctk.CTkLabel(self.scroll, text="VARIATIONS", text_color=MUTED, fg_color=BG,
                                    font=ctk.CTkFont(FONT, 11, "bold"))
        self.var_box = ctk.CTkFrame(self.scroll, fg_color=BG)
        self.var_info = ctk.CTkLabel(self.var_box, text="", text_color=MUTED, fg_color=BG, anchor="w",
                                     justify="left", wraplength=820, font=ctk.CTkFont(FONT, 11))
        self.var_info.pack(anchor="w", pady=(0, 2))

        self.other_hdr = ctk.CTkLabel(self.scroll, text="OTHER PLATFORMS", text_color=MUTED, fg_color=BG,
                                      font=ctk.CTkFont(FONT, 11, "bold"))
        self.other_hdr.pack(anchor="w", pady=(16, 2))
        self.other_box = ctk.CTkFrame(self.scroll, fg_color=BG)
        self.other_box.pack(fill="x")

        ctk.CTkLabel(self, text="Public data only  |  Twm3", text_color="#4a5163", fg_color=BG,
                     font=ctk.CTkFont(FONT, 11)).pack(pady=(0, 8))

    def _add_pinned(self, p):
        w = self._make_row(self.scroll, p["key"], self.icons[p["key"]])
        self.pinned_rows[p["key"]] = w
        self._set_row(w, "waiting")

    def _make_row(self, parent, name, icon):
        frame = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=10, border_width=1, border_color=BORDER)
        frame.pack(fill="x", pady=4)
        frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(frame, image=icon, text="", fg_color=CARD).grid(row=0, column=0, padx=(14, 12), pady=10)

        # plain tk widgets here: flat background, no canvas "boxes" behind the text
        mid = tk.Frame(frame, bg=CARD, bd=0, highlightthickness=0)
        mid.grid(row=0, column=1, sticky="w")
        tk.Label(mid, text=name, fg=TEXT, bg=CARD, font=(FONT, 11, "bold"),
                 anchor="w", bd=0).pack(anchor="w")
        link = tk.Label(mid, text="", fg=ACCENT, bg=CARD, cursor="hand2",
                        font=(FONT, 9), anchor="w", bd=0)
        link.pack(anchor="w")

        status = tk.Label(frame, text="", bg=CARD, font=(FONT, 9, "bold"), bd=0)
        status.grid(row=0, column=2, padx=10)
        btns = tk.Frame(frame, bg=CARD, bd=0, highlightthickness=0)
        btns.grid(row=0, column=3, padx=(0, 12))
        w = dict(frame=frame, link=link, status=status, btns=btns, url="")
        w["open"] = ctk.CTkButton(btns, text="Open", width=58, height=28, fg_color=CARD_HI,
                                  hover_color="#202638", command=lambda: webbrowser.open(w["url"]))
        w["copy"] = ctk.CTkButton(btns, text="Copy", width=58, height=28, fg_color=CARD_HI,
                                  hover_color="#202638", command=lambda: self._copy(w["url"]))
        w["open"].pack(side="left", padx=(0, 6))
        w["copy"].pack(side="left")
        link.bind("<Button-1>", lambda e: w["url"] and webbrowser.open(w["url"]))
        return w

    def _set_row(self, w, status, url=None):
        text, color = STATUS[status]
        w["status"].configure(text=text, fg=color)
        if url is not None:
            w["url"] = url
            w["link"].configure(text=url if len(url) < 80 else url[:77] + "...")
        has_link = bool(w["url"]) and status in ("found", "error", "manual")
        if has_link:
            w["btns"].grid()
        else:
            w["btns"].grid_remove()
        if status in ("waiting", "checking", "not found", "invalid") and url is None:
            w["link"].configure(text="")
            w["url"] = ""

    def _copy(self, url):
        self.clipboard_clear()
        self.clipboard_append(url)
        self.status_lbl.configure(text="Link copied")

    # ---- scan control
    def start(self):
        if self.running:
            return
        user = self.entry.get().strip().lstrip("@")
        if not user:
            return
        self.username = user
        self.scan_time = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.results = {}
        for r in self.other_rows + self.var_rows:
            r["frame"].destroy()
        self.other_rows, self.var_rows = [], []
        self.other_hdr.configure(text="OTHER PLATFORMS  |  0 found")

        for p in ALL_PINNED:
            w = self.pinned_rows[p["key"]]
            if p["key"] in self.pinned_in_data:
                self._set_row(w, "checking")
            else:
                url = p["fallback"].format(user)
                self.results[p["key"]] = {"status": "manual", "url": url}
                self._set_row(w, "manual", url)

        jobs = [("main", n, i, user, None) for n, i in self.sites.items()
                if self.adult.get() or not i.get("isNSFW")]

        # username variations: checked on the pinned platforms only (fast)
        self.variants = tools.make_variations(user) if self.var_sw.get() else []
        if self.variants:
            for p in ALL_PINNED:
                sn = self.pinned_site.get(p["key"])
                if sn:
                    for v in self.variants:
                        jobs.append(("var", sn, self.sites[sn], v, p["key"]))
            self.var_hdr.configure(text="VARIATIONS  |  0 found")
            self.var_info.configure(text="Tried: " + ",  ".join(self.variants))
            self.var_hdr.pack(anchor="w", pady=(16, 2), before=self.other_hdr)
            self.var_box.pack(fill="x", before=self.other_hdr)
        else:
            self.var_hdr.pack_forget()
            self.var_box.pack_forget()

        self.total, self.done = len(jobs), 0
        self.stop_evt.clear()
        self.running = True
        self.search_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.bar.set(0)
        self.status_lbl.configure(text=f"Scanning 0 / {self.total}")
        self._save_config()
        threading.Thread(target=self._worker,
                         args=(jobs, int(self.threads.get()), self.proxy.strip() or None),
                         daemon=True).start()

    def stop(self):
        if not self.running:
            return
        self.stop_evt.set()
        self.status_lbl.configure(text="Stopping...")

    def _worker(self, jobs, n, proxy):
        def task(job):
            kind, name, info, uname, pkey = job
            if self.stop_evt.is_set():
                return None
            try:
                res = check_site(name, info, uname, proxy=proxy)
                if res[2] == "found":
                    # control test: a random username must NOT be found on a healthy site
                    ctrl = check_site(name, info, random_username(), proxy=proxy)
                    if ctrl[2] == "found":
                        res = (res[0], res[1], "error")      # site answers "found" to anything
                return (kind, pkey, uname, res)
            except Exception:
                return (kind, pkey, uname, (name, info.get("url", "").format(uname), "error"))

        pool = ThreadPoolExecutor(max_workers=n)
        futs = [pool.submit(task, j) for j in jobs]
        for f in as_completed(futs):
            try:
                self.q.put(("result", f.result()))
            except Exception:
                self.q.put(("result", None))
        pool.shutdown(wait=False)
        self.q.put(("done", None))

    # ---- UI thread: consume results
    def _poll(self):
        try:
            for _ in range(200):
                kind, data = self.q.get_nowait()
                if kind == "result":
                    self._on_result(data)
                else:
                    self._on_done()
        except queue.Empty:
            pass
        self.after(80, self._poll)

    def _on_result(self, item):
        self.done += 1
        if item:
            kind, pkey, uname, (name, url, status) = item
            if kind == "main":
                pin = self.site_to_pinned.get(name)
                if pin:
                    self.results[pin] = {"status": status, "url": url}
                    self._set_row(self.pinned_rows[pin], status, url if status in ("found", "error") else None)
                elif status == "found":
                    self.results[name] = {"status": status, "url": url}
                    w = self._make_row(self.other_box, name, self.other_icon)
                    self._set_row(w, "found", url)
                    self.other_rows.append(w)
                    self.other_hdr.configure(text=f"OTHER PLATFORMS  |  {len(self.other_rows)} found")
            elif status == "found":                     # a username variation was found
                self.results[f"{pkey} [{uname}]"] = {"status": status, "url": url}
                w = self._make_row(self.var_box, f"{uname}   on   {pkey}", self.icons[pkey])
                self._set_row(w, "found", url)
                self.var_rows.append(w)
                self.var_hdr.configure(text=f"VARIATIONS  |  {len(self.var_rows)} found")
        if self.done % 5 == 0 or self.done == self.total:
            self.bar.set(self.done / max(self.total, 1))
            self.status_lbl.configure(text=f"Scanning {self.done} / {self.total}")

    def _on_done(self):
        self.running = False
        self.search_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        n_found = sum(1 for r in self.results.values() if r["status"] == "found")
        stopped = self.stop_evt.is_set()
        for k, w in self.pinned_rows.items():          # pinned rows still "checking" after a stop
            if self.results.get(k) is None and k in self.pinned_in_data:
                self._set_row(w, "waiting")
        self.bar.set(1 if not stopped else self.done / max(self.total, 1))
        self.status_lbl.configure(
            text=("Stopped  |  " if stopped else "Done  |  ") + f"{n_found} accounts found")
        rows = self._rows()
        if rows:
            tools.add_history(self.username, rows)
        if not stopped:
            self._notify_done()

    def _notify_done(self):
        if not self.sound_on:
            return
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass
        flash_taskbar(self)

    # ---- results -> rows / export
    @staticmethod
    def _group(key):
        if key in SOCIAL_KEYS:
            return "Social Media"
        if key in WORK_KEYS:
            return "Work"
        if key.endswith("]") and " [" in key:
            return "Variations"
        return "Other"

    def _rows(self):
        return [{"platform": k, "status": v["status"], "url": v["url"], "group": self._group(k)}
                for k, v in self.results.items() if v["status"] in ("found", "error", "manual")]

    def export(self):
        rows = self._rows()
        if not rows:
            messagebox.showinfo(APP_NAME, "Nothing to export yet.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".html", initialfile=f"{self.username}_report",
            filetypes=[("HTML report", "*.html"), ("CSV", "*.csv"), ("JSON", "*.json"), ("Text", "*.txt")])
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        with open(path, "w", encoding="utf-8", newline="") as f:
            if ext in (".html", ".htm"):
                f.write(tools.build_html(self.username, rows, self.scan_time, self.icon_uri, VERSION))
            elif ext == ".json":
                json.dump({"username": self.username, "results": rows}, f, indent=2, ensure_ascii=False)
            elif ext == ".txt":
                f.write("\n".join(f"{r['platform']}: {r['url']}  [{r['status']}]" for r in rows))
            else:
                w = csv.DictWriter(f, fieldnames=["platform", "status", "url", "group"])
                w.writeheader()
                w.writerows(rows)
        self.status_lbl.configure(text=f"Saved: {path}")
        if ext in (".html", ".htm"):
            try:
                webbrowser.open(Path(path).resolve().as_uri())
            except Exception:
                pass

    # ---- History window
    def open_history(self):
        if self._alive(self._hist_win):
            self._hist_win.lift()
            return
        win = self._top(f"History - {APP_NAME}", 800, 700)
        self._hist_win = win
        ctk.CTkLabel(win, text="Search history", font=ctk.CTkFont(FONT, 20, "bold"),
                     text_color=TEXT, fg_color=BG).pack(anchor="w", padx=22, pady=(18, 0))
        ctk.CTkLabel(win, text="Tick one search to view or re-run it, or two to compare them.",
                     font=ctk.CTkFont(FONT, 12), text_color=MUTED, fg_color=BG).pack(anchor="w", padx=22, pady=(0, 8))
        listf = ctk.CTkScrollableFrame(win, fg_color=CARD, height=250, border_width=1,
                                       border_color=BORDER, corner_radius=10)
        listf.pack(fill="x", padx=22)
        btns = ctk.CTkFrame(win, fg_color=BG)
        btns.pack(fill="x", padx=22, pady=10)
        out = ctk.CTkTextbox(win, fg_color=CARD, text_color=TEXT, border_width=1, border_color=BORDER,
                             font=("Consolas", 12), wrap="none")
        out.pack(fill="both", expand=True, padx=22, pady=(0, 18))
        out.configure(state="disabled")
        rows = []

        def show(text):
            out.configure(state="normal")
            out.delete("1.0", "end")
            out.insert("1.0", text)
            out.configure(state="disabled")

        def refresh():
            for child in listf.winfo_children():
                child.destroy()
            rows.clear()
            hist = tools.load_history()
            if not hist:
                ctk.CTkLabel(listf, text="No searches yet.", text_color=MUTED, fg_color=CARD).pack(pady=24)
                return
            for e in hist:
                var = tk.BooleanVar(value=False)
                label = f"{e['username'][:22]:<22}  {tools.pretty_time(e['time'])}    {e['found']} found"
                ctk.CTkCheckBox(listf, text=label, variable=var, fg_color=ACCENT, hover_color="#1f6fe0",
                                border_color=MUTED, text_color=TEXT, bg_color=CARD,
                                font=ctk.CTkFont("Consolas", 12)).pack(anchor="w", padx=12, pady=4)
                rows.append((var, e))

        def selected():
            return [e for v, e in rows if v.get()]

        def do_view():
            s = selected()
            show(tools.describe_entry(s[0]) if len(s) == 1 else "Tick exactly one search to view it.")

        def do_rerun():
            s = selected()
            if len(s) != 1:
                show("Tick exactly one search to re-run it.")
                return
            if self.running:
                show("A scan is running. Stop it first.")
                return
            self.entry.delete(0, "end")
            self.entry.insert(0, s[0]["username"])
            win.destroy()
            self.start()

        def do_compare():
            s = selected()
            show(tools.compare_runs(s[0], s[1]) if len(s) == 2 else "Tick exactly two searches to compare them.")

        def do_delete():
            s = selected()
            if not s:
                show("Tick the searches you want to delete.")
                return
            tools.delete_history([e["id"] for e in s])
            refresh()
            show(f"Deleted {len(s)} search(es).")

        def do_clear():
            if messagebox.askyesno(APP_NAME, "Delete the whole history?", parent=win):
                tools.clear_history()
                refresh()
                show("History cleared.")

        for text, cmd in (("View", do_view), ("Re-run", do_rerun), ("Compare", do_compare),
                          ("Delete", do_delete), ("Clear all", do_clear)):
            self._small_btn(btns, text, cmd, width=92).pack(side="left", padx=(0, 8))
        refresh()

    # ---- Settings window
    def open_settings(self):
        if self._alive(self._set_win):
            self._set_win.lift()
            return
        win = self._top(f"Settings - {APP_NAME}", 580, 400)
        self._set_win = win
        box = ctk.CTkFrame(win, fg_color=BG)
        box.pack(fill="both", expand=True, padx=24, pady=20)
        ctk.CTkLabel(box, text="Settings", font=ctk.CTkFont(FONT, 20, "bold"),
                     text_color=TEXT, fg_color=BG).pack(anchor="w")

        ctk.CTkLabel(box, text="PROXY", text_color=MUTED, fg_color=BG,
                     font=ctk.CTkFont(FONT, 11, "bold")).pack(anchor="w", pady=(18, 4))
        pe = ctk.CTkEntry(box, height=38, fg_color="#0c0e14", border_color=BORDER, text_color=TEXT,
                          placeholder_text="http://127.0.0.1:8080   or   socks5://127.0.0.1:9050")
        pe.pack(fill="x")
        if self.proxy:
            pe.insert(0, self.proxy)
        ctk.CTkLabel(box, text="Leave empty for a direct connection. SOCKS needs:  pip install requests[socks]",
                     text_color=MUTED, fg_color=BG, font=ctk.CTkFont(FONT, 11),
                     wraplength=520, justify="left").pack(anchor="w", pady=(6, 8))
        trow = ctk.CTkFrame(box, fg_color=BG)
        trow.pack(fill="x")
        msg = ctk.CTkLabel(trow, text="", text_color=MUTED, fg_color=BG, font=ctk.CTkFont(FONT, 12))

        def valid_proxy(p):
            return (not p) or bool(re.match(r"^(https?|socks4|socks5h?)://\S+$", p))

        def test():
            p = pe.get().strip()
            if not valid_proxy(p):
                msg.configure(text="Invalid format. Example: http://127.0.0.1:8080", text_color=RED)
                return
            msg.configure(text="Testing...", text_color=MUTED)

            def run():
                try:
                    proxies = {"http": p, "https": p} if p else None
                    ip = requests.get("https://api.ipify.org", proxies=proxies, timeout=10).text.strip()
                    text, color = f"OK - sites will see IP: {ip}", GREEN
                except Exception as ex:
                    text, color = f"Failed ({type(ex).__name__})", RED
                self.after(0, lambda: self._alive(win) and msg.configure(text=text, text_color=color))

            threading.Thread(target=run, daemon=True).start()

        self._small_btn(trow, "Test", test, width=80).pack(side="left")
        msg.pack(side="left", padx=12)

        ctk.CTkLabel(box, text="NOTIFICATIONS", text_color=MUTED, fg_color=BG,
                     font=ctk.CTkFont(FONT, 11, "bold")).pack(anchor="w", pady=(22, 4))
        sound = ctk.CTkSwitch(box, text="Sound and taskbar flash when a scan finishes", text_color=TEXT,
                              progress_color=ACCENT, font=ctk.CTkFont(FONT, 12), bg_color=BG)
        sound.pack(anchor="w")
        if self.sound_on:
            sound.select()

        def save():
            p = pe.get().strip()
            if not valid_proxy(p):
                msg.configure(text="Invalid proxy format. Example: http://127.0.0.1:8080", text_color=RED)
                return
            self.proxy = p
            self.sound_on = bool(sound.get())
            self._save_config()
            win.destroy()

        ctk.CTkButton(box, text="Save", width=110, height=38, fg_color=ACCENT, hover_color="#1f6fe0",
                      font=ctk.CTkFont(FONT, 13, "bold"), command=save).pack(anchor="e", side="bottom")

    # ---- About window
    def open_about(self):
        if self._alive(self._about_win):
            self._about_win.lift()
            return
        win = self._top(f"About - {APP_NAME}", 580, 700)
        self._about_win = win
        box = ctk.CTkFrame(win, fg_color=BG)
        box.pack(fill="both", expand=True, padx=24, pady=20)
        ctk.CTkLabel(box, text=APP_NAME, font=ctk.CTkFont(FONT, 24, "bold"),
                     text_color=TEXT, fg_color=BG).pack(anchor="w")
        ctk.CTkLabel(box, text=f"Version {VERSION}", font=ctk.CTkFont(FONT, 12),
                     text_color=MUTED, fg_color=BG).pack(anchor="w")
        ctk.CTkLabel(box, text="Find where a username appears across hundreds of platforms.",
                     font=ctk.CTkFont(FONT, 13), text_color=TEXT, fg_color=BG, wraplength=520,
                     justify="left").pack(anchor="w", pady=(12, 0))

        ctk.CTkLabel(box, text="FOLLOW US AND JOIN THE FAMILY", text_color=MUTED, fg_color=BG,
                     font=ctk.CTkFont(FONT, 11, "bold")).pack(anchor="w", pady=(20, 2))
        for title, url, key in LINKS:
            self._link_row(box, title, url, self.icons[key] if key else self.web_icon)

        ctk.CTkLabel(box, text="CONTACT", text_color=MUTED, fg_color=BG,
                     font=ctk.CTkFont(FONT, 11, "bold")).pack(anchor="w", pady=(20, 2))
        self._link_row(box, "Telegram (direct)", CONTACT_URL, self.icons["Telegram"])

        ctk.CTkLabel(box, text="Public data only  |  Twm3", text_color="#4a5163", fg_color=BG,
                     font=ctk.CTkFont(FONT, 11)).pack(side="bottom", pady=(10, 0))

    def _link_row(self, parent, title, url, icon):
        frame = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=10, border_width=1, border_color=BORDER)
        frame.pack(fill="x", pady=4)
        frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(frame, image=icon, text="", fg_color=CARD).grid(row=0, column=0, padx=(14, 12), pady=8)
        mid = tk.Frame(frame, bg=CARD, bd=0, highlightthickness=0)
        mid.grid(row=0, column=1, sticky="w")
        tk.Label(mid, text=title, fg=TEXT, bg=CARD, font=(FONT, 11, "bold"), anchor="w", bd=0).pack(anchor="w")
        link = tk.Label(mid, text=short_url(url), fg=ACCENT, bg=CARD, cursor="hand2",
                        font=(FONT, 9), anchor="w", bd=0)
        link.pack(anchor="w")
        link.bind("<Button-1>", lambda e: webbrowser.open(url))
        ctk.CTkButton(frame, text="Open", width=64, height=28, fg_color=CARD_HI, hover_color="#202638",
                      command=lambda: webbrowser.open(url)).grid(row=0, column=2, padx=12)


if __name__ == "__main__":
    App().mainloop()
