"""K.A.I. — a futuristic personal desktop assistant.

Run with: python kai_app.py
Designed for Windows 10/11 and VS Code.
"""
from __future__ import annotations

import math
import os
import re
import json
import hashlib
import hmac
import secrets
import webbrowser
import sqlite3
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "kai_data.sqlite3"
load_dotenv(BASE_DIR / ".env")

APP_NAME = "K.A.I."
MODEL = os.getenv("OPENAI_MODEL", "gpt-6.2-astra").strip() or "gpt-6.2-astra"
WEB_SEARCH_ENABLED = os.getenv("KAI_WEB_SEARCH", "true").strip().lower() in {"1", "true", "yes", "on"}
AUTH_PATH = BASE_DIR / ".kai_auth.json"

# Original sci-fi inspired palette. K.A.I. is not a reproduction of a movie character.
BG = "#050B13"
PANEL = "#0B1724"
PANEL_ALT = "#0E2030"
EDGE = "#173B50"
CYAN = "#52D8F5"
CYAN_SOFT = "#9DEBFA"
BLUE = "#287FD0"
TEXT = "#E7F5FA"
MUTED = "#7897A8"
GREEN = "#63E6B0"
AMBER = "#F2BF65"
RED = "#F07878"


# ---------------------------- Local password gate ----------------------------
class PasswordGate:
    """First-run password setup and local login. Only a PBKDF2 hash is stored."""

    ITERATIONS = 350_000

    def __init__(self, root: tk.Tk):
        self.root = root
        self.authenticated = False
        self.first_setup = not AUTH_PATH.exists()
        self.window = tk.Toplevel(root)
        self.window.title("K.A.I. | Keamanan")
        self.window.configure(bg=BG)
        self.window.resizable(False, False)
        self.window.geometry("470x390" if self.first_setup else "470x330")
        self.window.attributes("-topmost", True)
        self.window.protocol("WM_DELETE_WINDOW", self.cancel)

        card = tk.Frame(self.window, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        card.pack(fill="both", expand=True, padx=18, pady=18)
        tk.Label(card, text="K.A.I.", bg=PANEL, fg=CYAN,
                 font=("Segoe UI", 25, "bold")).pack(pady=(22, 3))
        tk.Label(card, text="AKSES SISTEM PRIBADI", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(pady=(0, 16))

        heading = "Buat kata sandi K.A.I." if self.first_setup else "Masukkan kata sandi"
        detail = ("Pertama kali digunakan? Buat kata sandi untuk melindungi akses aplikasi ini."
                  if self.first_setup else "Akses K.A.I. hanya tersedia setelah kata sandi benar.")
        tk.Label(card, text=heading, bg=PANEL, fg=TEXT,
                 font=("Segoe UI", 13, "bold")).pack()
        tk.Label(card, text=detail, bg=PANEL, fg=MUTED, wraplength=385,
                 justify="center", font=("Segoe UI", 8)).pack(pady=(5, 13))

        self.password_entry = tk.Entry(card, show="●", bg="#06111B", fg=TEXT,
                                        insertbackground=CYAN, relief="flat",
                                        font=("Segoe UI", 11), highlightthickness=1,
                                        highlightbackground=EDGE, highlightcolor=CYAN)
        self.password_entry.pack(fill="x", padx=32, ipady=9)
        self.confirm_entry = None
        if self.first_setup:
            self.confirm_entry = tk.Entry(card, show="●", bg="#06111B", fg=TEXT,
                                          insertbackground=CYAN, relief="flat",
                                          font=("Segoe UI", 11), highlightthickness=1,
                                          highlightbackground=EDGE, highlightcolor=CYAN)
            self.confirm_entry.pack(fill="x", padx=32, ipady=9, pady=(9, 0))
            self.confirm_entry.insert(0, "")
            self.confirm_entry.bind("<Return>", lambda _e: self.submit())
        self.password_entry.bind("<Return>", lambda _e: self.submit())

        self.status = tk.StringVar(value="Minimal 8 karakter. Kata sandi tidak disimpan sebagai teks biasa." if self.first_setup else "")
        tk.Label(card, textvariable=self.status, bg=PANEL, fg=AMBER,
                 wraplength=390, justify="center", font=("Segoe UI", 8)).pack(pady=(10, 8))
        button_text = "BUAT KATA SANDI" if self.first_setup else "BUKA K.A.I."
        tk.Button(card, text=button_text, command=self.submit, bg="#126B8B", fg="white",
                  activebackground="#1685A9", activeforeground="white", relief="flat",
                  font=("Segoe UI", 9, "bold"), cursor="hand2").pack(fill="x", padx=32, ipady=10)
        tk.Label(card, text="Kata sandi ini hanya mengunci aplikasi di akun Windows ini.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 7)).pack(pady=(12, 0))
        self.window.update_idletasks()
        self._center_window()
        self.window.grab_set()
        self.window.after(120, self.password_entry.focus_set)

    def _center_window(self):
        self.window.update_idletasks()
        w, h = self.window.winfo_width(), self.window.winfo_height()
        sw, sh = self.window.winfo_screenwidth(), self.window.winfo_screenheight()
        self.window.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

    @classmethod
    def _derive(cls, password: str, salt: bytes) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, cls.ITERATIONS)

    def submit(self):
        password = self.password_entry.get()
        if not password:
            self.status.set("Kata sandi belum diisi.")
            return
        if self.first_setup:
            confirm = self.confirm_entry.get() if self.confirm_entry else ""
            if len(password) < 8:
                self.status.set("Gunakan minimal 8 karakter.")
                return
            if password != confirm:
                self.status.set("Konfirmasi kata sandi belum cocok.")
                self.confirm_entry.delete(0, "end")
                return
            salt = secrets.token_bytes(16)
            payload = {
                "version": 1,
                "salt": salt.hex(),
                "hash": self._derive(password, salt).hex(),
                "iterations": self.ITERATIONS,
            }
            try:
                AUTH_PATH.write_text(json.dumps(payload), encoding="utf-8")
                try:
                    AUTH_PATH.chmod(0o600)
                except OSError:
                    pass
            except OSError as exc:
                self.status.set(f"Tidak dapat menyimpan pengaturan keamanan: {exc}")
                return
            self.authenticated = True
            self.window.destroy()
            return

        try:
            data = json.loads(AUTH_PATH.read_text(encoding="utf-8"))
            salt = bytes.fromhex(data["salt"])
            expected = bytes.fromhex(data["hash"])
            iterations = int(data.get("iterations", self.ITERATIONS))
            candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
            if hmac.compare_digest(candidate, expected):
                self.authenticated = True
                self.window.destroy()
                return
            self.status.set("Kata sandi salah. Silakan coba lagi.")
            self.password_entry.delete(0, "end")
            self.password_entry.focus_set()
        except Exception as exc:
            self.status.set(f"File keamanan tidak dapat dibaca: {exc}")

    def cancel(self):
        self.authenticated = False
        self.window.destroy()


# ------------------------------- Local storage -------------------------------
class Store:
    """SQLite storage for reminders, memories, and recent chat messages."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def connect(self):
        con = sqlite3.connect(self.db_path, timeout=10)
        con.row_factory = sqlite3.Row
        return con

    def _init_db(self):
        with self.connect() as con:
            con.execute("""CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                kind TEXT NOT NULL,
                due_at TEXT NOT NULL,
                repeat_daily INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                notified INTEGER NOT NULL DEFAULT 0
            )""")
            con.execute("""CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                note TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""")
            con.execute("""CREATE TABLE IF NOT EXISTS chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""")

    def add_reminder(self, title: str, kind: str, due_at: datetime,
                     repeat_daily: bool, notes: str = ""):
        with self.connect() as con:
            con.execute(
                "INSERT INTO reminders(title, kind, due_at, repeat_daily, notes) VALUES (?, ?, ?, ?, ?)",
                (title, kind, due_at.isoformat(timespec="minutes"), int(repeat_daily), notes),
            )

    def get_upcoming(self, limit: int = 40):
        now = datetime.now().isoformat(timespec="minutes")
        with self.connect() as con:
            return con.execute(
                "SELECT * FROM reminders WHERE notified = 0 AND due_at >= ? ORDER BY due_at LIMIT ?",
                (now, limit),
            ).fetchall()

    def get_due(self):
        now = datetime.now().isoformat(timespec="minutes")
        with self.connect() as con:
            return con.execute(
                "SELECT * FROM reminders WHERE notified = 0 AND due_at <= ? ORDER BY due_at",
                (now,),
            ).fetchall()

    def get_today(self):
        today = datetime.now().date().isoformat()
        with self.connect() as con:
            return con.execute(
                "SELECT * FROM reminders WHERE notified = 0 AND substr(due_at, 1, 10) = ? ORDER BY due_at",
                (today,),
            ).fetchall()

    def complete_reminder(self, row):
        with self.connect() as con:
            if row["repeat_daily"]:
                next_due = datetime.fromisoformat(row["due_at"])
                now = datetime.now()
                while next_due <= now:
                    next_due += timedelta(days=1)
                con.execute("UPDATE reminders SET due_at = ? WHERE id = ?",
                            (next_due.isoformat(timespec="minutes"), row["id"]))
            else:
                con.execute("UPDATE reminders SET notified = 1 WHERE id = ?", (row["id"],))

    def delete_reminder(self, reminder_id: int):
        with self.connect() as con:
            con.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))

    def save_memory(self, note: str):
        with self.connect() as con:
            con.execute(
                "INSERT INTO memories(note, created_at) VALUES (?, ?)",
                (note, datetime.now().isoformat(timespec="seconds")),
            )

    def get_memories(self, limit: int = 40):
        with self.connect() as con:
            return con.execute(
                "SELECT * FROM memories ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()

    def delete_memory(self, memory_id: int):
        with self.connect() as con:
            con.execute("DELETE FROM memories WHERE id = ?", (memory_id,))

    def save_chat(self, role: str, content: str):
        with self.connect() as con:
            con.execute(
                "INSERT INTO chat_history(role, content, created_at) VALUES (?, ?, ?)",
                (role, content, datetime.now().isoformat(timespec="seconds")),
            )
            con.execute("""DELETE FROM chat_history WHERE id NOT IN
                          (SELECT id FROM chat_history ORDER BY id DESC LIMIT 40)""")

    def get_chat(self, limit: int = 14):
        with self.connect() as con:
            rows = con.execute(
                "SELECT role, content FROM chat_history ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return list(reversed(rows))


# ------------------------------ AI connection --------------------------------
class KaiAssistant:
    """OpenAI assistant with optional live web research and local context."""

    def __init__(self, store: Store):
        self.store = store
        self.client = None
        self.api_ready = False
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if api_key and api_key not in {"isi_api_key_di_sini", "your_api_key_here", "put_your_api_key_here"}:
            try:
                from openai import OpenAI
                self.client = OpenAI(api_key=api_key)
                self.api_ready = True
            except Exception:
                self.client = None
                self.api_ready = False

    def answer(self, question: str) -> str:
        if not self.client:
            return (
                "Koneksi AI belum diatur. Buka file .env, masukkan OPENAI_API_KEY milik Anda, "
                "simpan, lalu mulai ulang K.A.I. Fitur jadwal dan memori lokal tetap dapat digunakan."
            )

        memories = self.store.get_memories(limit=30)
        memory_text = "\n".join(f"- {m['note']}" for m in memories) or "Belum ada ingatan yang disimpan."
        reminders = self.store.get_upcoming(limit=16)
        kind_names = {"Task": "Kegiatan", "Exam": "Ujian", "Prayer": "Sholat", "Reminder": "Pengingat"}
        schedule_text = "\n".join(
            f"- {r['title']} ({kind_names.get(r['kind'], r['kind'])}), {r['due_at'].replace('T', ' ')}"
            for r in reminders
        ) or "Belum ada jadwal mendatang."
        messages = [{"role": row["role"], "content": row["content"]}
                    for row in self.store.get_chat()]

        instructions = (
            "Anda adalah K.A.I. (Knowledge Assistance Intelligence), asisten AI desktop pribadi milik Master Kai. "
            "Gunakan Bahasa Indonesia yang alami sebagai bahasa utama, kecuali pengguna meminta bahasa lain. "
            "Gaya bicara tenang, cerdas, ringkas, sopan, responsif, dan bernuansa asisten futuristik orisinal. "
            "Jangan mengaku sebagai JARVIS atau karakter film, dan jangan meniru suara aktor. "
            "Berusahalah membantu pertanyaan dari beragam bidang dengan penjelasan yang akurat dan mudah dipahami. "
            "Namun jangan memberikan panduan yang memfasilitasi tindakan berbahaya, melukai diri/orang lain, "
            "kejahatan, eksploitasi, atau pelanggaran hukum; arahkan ke informasi yang aman dan pencegahan. "
            "Jangan pernah berpura-pura telah menambah, mengubah, atau menghapus jadwal/ingatan jika aplikasi belum melakukannya. "
            "Aplikasi menyimpan ingatan jika pengguna mengetik 'ingat: ...' dan menyimpan jadwal melalui menu Tambah Jadwal. "
            "Gunakan konteks ingatan dan jadwal di bawah jika relevan. Akui ketidakpastian dan jangan mengarang fakta.\n\n"
            "PENELITIAN DAN PEMERIKSAAN SUMBER: Untuk pertanyaan faktual, penjelasan konsep, sains, teknologi, "
            "sejarah, kesehatan, hukum, pendidikan, data statistik, atau topik yang membutuhkan pemahaman yang benar, "
            "WAJIB gunakan alat web_search sebelum menjawab jika alat tersedia. Utamakan jurnal ilmiah yang ditelaah sejawat, "
            "systematic review/meta-analysis, basis data penelitian (misalnya PubMed), publikasi universitas, standar resmi, "
            "serta situs pemerintah atau lembaga tepercaya. Bandingkan sumber bila isu diperdebatkan. Periksa tanggal publikasi, "
            "metode, ukuran sampel, dan keterbatasan bila relevan. Bedakan artikel peer-reviewed, preprint, laporan resmi, "
            "dan opini. Jangan menganggap hasil pencarian pertama pasti benar. Jangan pernah mengarang judul jurnal, penulis, "
            "DOI, tautan, tanggal, kutipan, atau angka. Jika sumber berkualitas tidak ditemukan, katakan secara terbuka. "
            "Cantumkan bagian 'Sumber' berisi judul sumber dan tautan Markdown yang dapat dibuka. Jelaskan bila bukti masih terbatas.\n\n"
            "Untuk percakapan santai atau tugas menulis yang tidak memerlukan verifikasi fakta, tidak perlu mencari web. "
            "Untuk informasi medis, hukum, atau keselamatan, berikan penjelasan umum yang hati-hati dan anjurkan bantuan "
            "orang dewasa tepercaya atau tenaga profesional bila keputusan nyata diperlukan.\n\n"
            f"Waktu lokal komputer: {datetime.now().strftime('%A, %d %B %Y %H:%M')}\n\n"
            f"INGATAN PENGGUNA:\n{memory_text}\n\n"
            f"JADWAL MENDATANG:\n{schedule_text}"
        )
        request = {
            "model": MODEL,
            "instructions": instructions,
            "input": messages,
        }
        if WEB_SEARCH_ENABLED:
            request["tools"] = [{"type": "web_search", "search_context_size": "high"}]
            request["tool_choice"] = "auto"
        try:
            response = self.client.responses.create(**request)
            return (response.output_text or "Maaf, K.A.I. belum menerima jawaban. Silakan coba lagi.").strip()
        except Exception as exc:
            return (
                "K.A.I. tidak dapat tersambung ke layanan AI. Periksa koneksi internet, API key, "
                f"akses model, dan pengaturan pencarian web. Detail teknis: {exc}"
            )


# ------------------------------- Main desktop --------------------------------
class KaiApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.store = Store()
        self.assistant = KaiAssistant(self.store)
        self.root.title("K.A.I. | Asisten Pribadi")
        self.root.geometry("1180x780")
        self.root.minsize(1000, 660)
        self.root.configure(bg=BG)
        self.root.attributes("-topmost", True)
        self.always_on_top = True
        self.speak_enabled = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="SISTEM SIAP" if self.assistant.api_ready else "MODE LOKAL · API BELUM DIATUR")
        self.clock_var = tk.StringVar(value="")
        self._thinking_marker = False
        self._build_styles()
        self._build_ui()
        self._welcome()
        self.refresh_schedule()
        self._update_clock()
        self._animate_reactor()
        self.root.after(10000, self.check_reminders)

    def _build_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Kai.TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("PanelAlt.TFrame", background=PANEL_ALT)
        style.configure("Kai.TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 8))
        style.configure("Panel.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 9))
        style.configure("PanelMuted.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 8))
        style.configure("Title.TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 24, "bold"))
        style.configure("Section.TLabel", background=PANEL, foreground=CYAN_SOFT, font=("Segoe UI", 9, "bold"))
        style.configure("Kai.TButton", font=("Segoe UI", 9, "bold"), padding=(11, 8),
                        background="#142B3C", foreground=TEXT, borderwidth=0)
        style.map("Kai.TButton", background=[("active", "#1B4055")])
        style.configure("Accent.TButton", font=("Segoe UI", 9, "bold"), padding=(12, 9),
                        background="#126B8B", foreground="white", borderwidth=0)
        style.map("Accent.TButton", background=[("active", "#1685A9")])
        style.configure("TCheckbutton", background=PANEL, foreground=MUTED, font=("Segoe UI", 8))
        style.map("TCheckbutton", background=[("active", PANEL)], foreground=[("active", CYAN_SOFT)])
        style.configure("TEntry", fieldbackground="#07111C", foreground=TEXT, insertcolor=TEXT,
                        bordercolor=EDGE, lightcolor=EDGE, darkcolor=EDGE, padding=8)
        style.configure("TCombobox", fieldbackground="#07111C", foreground=TEXT, padding=6)

    def _build_ui(self):
        # Header
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=24, pady=(18, 12))
        brand = tk.Frame(header, bg=BG)
        brand.pack(side="left", fill="y")
        tk.Label(brand, text="K.A.I.", bg=BG, fg=CYAN, font=("Segoe UI Semibold", 27, "bold")).pack(anchor="w")
        tk.Label(brand, text="KECERDASAN PRIBADI  /  SISTEM DESKTOP", bg=BG,
                 fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 2))
        tk.Label(brand, text="WELCOME MASTER KAI", bg=BG, fg=GREEN,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(5, 0))
        right = tk.Frame(header, bg=BG)
        right.pack(side="right", anchor="e")
        tk.Label(right, textvariable=self.clock_var, bg=BG, fg=CYAN_SOFT,
                 font=("Consolas", 10, "bold")).pack(anchor="e")
        status_line = tk.Frame(right, bg=BG)
        status_line.pack(anchor="e", pady=(5, 0))
        self.status_dot = tk.Canvas(status_line, width=9, height=9, bg=BG, highlightthickness=0)
        self.status_dot.pack(side="left", padx=(0, 6))
        self.status_dot.create_oval(1, 1, 8, 8, fill=GREEN if self.assistant.api_ready else AMBER, outline="")
        self.status_label = tk.Label(status_line, textvariable=self.status_var, bg=BG, fg=MUTED,
                                     font=("Segoe UI", 8, "bold"))
        self.status_label.pack(side="left")

        separator = tk.Frame(self.root, bg=EDGE, height=1)
        separator.pack(fill="x", padx=24, pady=(0, 14))

        # Main columns
        main = tk.Frame(self.root, bg=BG)
        main.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        main.grid_columnconfigure(0, weight=7, uniform="main")
        main.grid_columnconfigure(1, weight=3, uniform="main")
        main.grid_rowconfigure(0, weight=1)

        # Chat console
        console = tk.Frame(main, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        console.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        console.grid_rowconfigure(1, weight=1)
        console.grid_columnconfigure(0, weight=1)
        console_head = tk.Frame(console, bg=PANEL)
        console_head.grid(row=0, column=0, sticky="ew", padx=17, pady=(15, 10))
        tk.Label(console_head, text="PUSAT PERCAKAPAN", bg=PANEL, fg=CYAN_SOFT,
                 font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Label(console_head, text="BAHASA INDONESIA  /  TEKS + SUARA", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8)).pack(side="right")

        chat_frame = tk.Frame(console, bg="#06111B")
        chat_frame.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 10))
        chat_frame.grid_rowconfigure(0, weight=1)
        chat_frame.grid_columnconfigure(0, weight=1)
        self.chat_box = tk.Text(
            chat_frame, wrap="word", state="disabled", bg="#06111B", fg=TEXT,
            insertbackground=CYAN, relief="flat", padx=16, pady=15,
            font=("Segoe UI", 10), spacing1=4, spacing3=9, selectbackground="#17536B",
        )
        scroll = ttk.Scrollbar(chat_frame, command=self.chat_box.yview)
        self.chat_box.configure(yscrollcommand=scroll.set)
        self.chat_box.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.chat_box.tag_configure("kai", foreground=CYAN, font=("Segoe UI", 9, "bold"))
        self.chat_box.tag_configure("you", foreground=GREEN, font=("Segoe UI", 9, "bold"))
        self.chat_box.tag_configure("body", foreground=TEXT, lmargin1=2, lmargin2=2)
        self.chat_box.tag_configure("system", foreground=MUTED, font=("Segoe UI", 8, "italic"))
        self.chat_box.tag_configure("source_link", foreground=CYAN_SOFT, underline=True)
        self.chat_box.tag_bind("source_link", "<Button-1>", self._open_source_link)
        self.chat_box.tag_bind("source_link", "<Enter>", lambda _e: self.chat_box.configure(cursor="hand2"))
        self.chat_box.tag_bind("source_link", "<Leave>", lambda _e: self.chat_box.configure(cursor=""))

        input_area = tk.Frame(console, bg=PANEL)
        input_area.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 12))
        input_area.grid_columnconfigure(0, weight=1)
        self.entry = tk.Entry(input_area, bg="#07111C", fg=TEXT, insertbackground=CYAN,
                              relief="flat", font=("Segoe UI", 10), bd=0,
                              highlightthickness=1, highlightbackground=EDGE,
                              highlightcolor=CYAN)
        self.entry.grid(row=0, column=0, sticky="ew", ipady=12, padx=(0, 8))
        self.entry.insert(0, "Ketik pesan atau tanyakan sesuatu kepada K.A.I....")
        self.entry.configure(fg=MUTED)
        self.entry.bind("<FocusIn>", self._clear_placeholder)
        self.entry.bind("<FocusOut>", self._restore_placeholder)
        self.entry.bind("<Return>", lambda _event: self.send_message())
        ttk.Button(input_area, text="SUARA", command=self.listen, style="Kai.TButton").grid(row=0, column=1, padx=(0, 7))
        ttk.Button(input_area, text="KIRIM  ↗", command=self.send_message, style="Accent.TButton").grid(row=0, column=2)
        self.input_hint = tk.Label(console, text="TIPS  ·  Ketik 'ingat: ...' untuk menyimpan catatan ke memori K.A.I.",
                                   bg=PANEL, fg=MUTED, font=("Segoe UI", 8))
        self.input_hint.grid(row=3, column=0, sticky="w", padx=16, pady=(0, 11))

        # Right control column
        side = tk.Frame(main, bg=BG)
        side.grid(row=0, column=1, sticky="nsew")
        side.grid_columnconfigure(0, weight=1)
        side.grid_rowconfigure(1, weight=1)

        reactor_panel = tk.Frame(side, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        reactor_panel.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        tk.Label(reactor_panel, text="STATUS INTI", bg=PANEL, fg=CYAN_SOFT,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=14, pady=(12, 0))
        self.reactor = tk.Canvas(reactor_panel, width=250, height=190, bg=PANEL, highlightthickness=0)
        self.reactor.pack(fill="x", padx=4, pady=(0, 2))
        self.reactor_angle = 0
        self.reactor_phase = 0

        quick = tk.Frame(side, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        quick.grid(row=1, column=0, sticky="nsew", pady=(0, 12))
        quick.grid_rowconfigure(2, weight=1)
        tk.Label(quick, text="PUSAT AKTIVITAS", bg=PANEL, fg=CYAN_SOFT,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=14, pady=(13, 10))
        actions = tk.Frame(quick, bg=PANEL)
        actions.pack(fill="x", padx=12)
        ttk.Button(actions, text="＋  TAMBAH JADWAL", command=self.add_reminder_dialog,
                   style="Accent.TButton").pack(fill="x", pady=(0, 7))
        action_row = tk.Frame(actions, bg=PANEL)
        action_row.pack(fill="x")
        ttk.Button(action_row, text="BANK INGATAN", command=self.memory_dialog,
                   style="Kai.TButton").pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(action_row, text="MUAT ULANG", command=self.refresh_schedule,
                   style="Kai.TButton").pack(side="left", fill="x", expand=True, padx=(4, 0))

        tk.Frame(quick, bg=EDGE, height=1).pack(fill="x", padx=13, pady=12)
        schedule_head = tk.Frame(quick, bg=PANEL)
        schedule_head.pack(fill="x", padx=14)
        tk.Label(schedule_head, text="JADWAL MENDATANG", bg=PANEL, fg=CYAN_SOFT,
                 font=("Segoe UI", 8, "bold")).pack(side="left")
        tk.Label(schedule_head, text="LOKAL", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 7, "bold")).pack(side="right")
        schedule_wrap = tk.Frame(quick, bg="#06111B")
        schedule_wrap.pack(fill="both", expand=True, padx=12, pady=(8, 10))
        self.schedule_list = tk.Listbox(schedule_wrap, height=7, bg="#06111B", fg=TEXT,
                                        selectbackground="#17445C", selectforeground=CYAN_SOFT,
                                        relief="flat", bd=0, font=("Segoe UI", 8),
                                        activestyle="none", highlightthickness=0)
        self.schedule_list.pack(fill="both", expand=True, padx=8, pady=7)

        # Footer controls
        footer = tk.Frame(self.root, bg=BG)
        footer.pack(fill="x", padx=24, pady=(0, 13))
        ttk.Checkbutton(footer, text="Bacakan jawaban", variable=self.speak_enabled).pack(side="left")
        self.topmost_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(footer, text="Selalu di atas", variable=self.topmost_var,
                        command=self.toggle_topmost).pack(side="left", padx=(18, 0))
        tk.Label(footer, text="K.A.I. DESKTOP  ·  MEMORI LOKAL  ·  BUILD 03.0",
                 bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(side="right")

    # ----------------------------- UI helpers --------------------------------
    def _clear_placeholder(self, _event=None):
        if self.entry.get() == "Ketik pesan atau tanyakan sesuatu kepada K.A.I....":
            self.entry.delete(0, "end")
            self.entry.configure(fg=TEXT)

    def _restore_placeholder(self, _event=None):
        if not self.entry.get().strip():
            self.entry.insert(0, "Ketik pesan atau tanyakan sesuatu kepada K.A.I....")
            self.entry.configure(fg=MUTED)

    def _update_clock(self):
        now = datetime.now()
        weekdays = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
        months = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
        self.clock_var.set(f"{weekdays[now.weekday()]}, {now.day:02d} {months[now.month - 1]}   {now:%H:%M:%S}")
        self.root.after(1000, self._update_clock)

    def _animate_reactor(self):
        canvas = self.reactor
        canvas.delete("all")
        w = max(canvas.winfo_width(), 230)
        h = max(canvas.winfo_height(), 180)
        cx, cy = w / 2, h / 2 + 1
        self.reactor_angle = (self.reactor_angle + 2.2) % 360
        self.reactor_phase += 0.12
        pulse = 2.5 * (1 + math.sin(self.reactor_phase))
        for radius, color, width in [(67, "#12384A", 1), (57, "#1E6A83", 1), (43, "#267B96", 2), (31, "#174C65", 1)]:
            canvas.create_oval(cx-radius, cy-radius, cx+radius, cy+radius, outline=color, width=width)
        for i in range(48):
            angle = math.radians(self.reactor_angle + i * 7.5)
            r1, r2 = 70, 76 if i % 4 == 0 else 73
            x1, y1 = cx + math.cos(angle)*r1, cy + math.sin(angle)*r1
            x2, y2 = cx + math.cos(angle)*r2, cy + math.sin(angle)*r2
            canvas.create_line(x1, y1, x2, y2, fill=CYAN if i % 4 == 0 else "#245066", width=2 if i % 4 == 0 else 1)
        canvas.create_oval(cx-23-pulse/2, cy-23-pulse/2, cx+23+pulse/2, cy+23+pulse/2,
                           fill="#0D3143", outline=CYAN, width=2)
        canvas.create_oval(cx-12, cy-12, cx+12, cy+12, fill=CYAN, outline=CYAN_SOFT, width=1)
        canvas.create_text(cx, cy+91, text="INTI SARAF  /  AKTIF", fill=GREEN,
                           font=("Consolas", 8, "bold"))
        self.root.after(50, self._animate_reactor)

    def _welcome(self):
        self._append_chat("K.A.I.",
            "Welcome Master Kai. Saya K.A.I., asisten pribadi Anda. Sistem percakapan, suara, "
            "pengelola jadwal, dan bank ingatan siap digunakan. Apa yang dapat saya bantu?")
        if not self.assistant.api_ready:
            self._append_chat("SYSTEM", "KONEKSI AI BELUM AKTIF  ·  Tambahkan OPENAI_API_KEY ke file .env untuk mengaktifkan percakapan AI.")

    def _append_chat(self, speaker: str, content: str):
        self.chat_box.configure(state="normal")
        if speaker in {"You", "Anda", "Master Kai"}:
            tag = "you"
        elif speaker == "SYSTEM":
            tag = "system"
        else:
            tag = "kai"
        self.chat_box.insert("end", f"{speaker.upper()}  //\n", tag)
        body_start = self.chat_box.index("end-1c")
        clean_content = content.strip()
        self.chat_box.insert("end", clean_content + "\n\n", "body")
        for match in re.finditer(r"https?://[^\s)\]>]+", clean_content):
            start = self.chat_box.index(f"{body_start}+{match.start()}c")
            finish = self.chat_box.index(f"{body_start}+{match.end()}c")
            self.chat_box.tag_add("source_link", start, finish)
        self.chat_box.configure(state="disabled")
        self.chat_box.see("end")

    def _open_source_link(self, event):
        index = self.chat_box.index(f"@{event.x},{event.y}")
        ranges = self.chat_box.tag_prevrange("source_link", index)
        if not ranges:
            return
        url = self.chat_box.get(ranges[0], ranges[1]).rstrip(".,;:!?]")
        if url.startswith(("https://", "http://")):
            webbrowser.open(url)

    def _set_status(self, message: str, color: str | None = None):
        self.status_var.set(message.upper())
        if color:
            self.status_dot.delete("all")
            self.status_dot.create_oval(1, 1, 8, 8, fill=color, outline="")

    # ------------------------------ Chat logic --------------------------------
    def send_message(self):
        question = self.entry.get().strip()
        if not question or question == "Ketik pesan atau tanyakan sesuatu kepada K.A.I....":
            return
        self.entry.delete(0, "end")
        self.entry.configure(fg=TEXT)
        self._append_chat("Master Kai", question)
        self.store.save_chat("user", question)

        lower = question.lower().strip()
        if lower.startswith("ingat:") or lower.startswith("remember:") or lower.startswith("ingat ini:") or lower.startswith("remember this:"):
            note = question.split(":", 1)[1].strip()
            if note:
                self.store.save_memory(note)
                answer = "Baik, Master Kai. Catatan tersebut sudah disimpan ke bank ingatan lokal."
            else:
                answer = "Silakan tulis catatan setelah perintah 'ingat:'."
            self._complete_local_answer(answer)
            return

        if lower in {"jadwal", "jadwal saya", "tampilkan jadwal", "jadwal hari ini", "apa jadwal saya hari ini?", "kegiatan hari ini apa?", "schedule", "my schedule", "show schedule"}:
            rows = self.store.get_today()
            if rows:
                lines = [f"• {r['due_at'][11:16]} — {r['title']} [{self._kind_label(r['kind'])}]" for r in rows]
                answer = "Berikut jadwal Anda hari ini:\n" + "\n".join(lines)
            else:
                answer = "Belum ada jadwal tersimpan untuk hari ini."
            self._complete_local_answer(answer)
            return

        self._append_chat("K.A.I.", "Sedang memproses permintaan Anda...")
        self._thinking_marker = True
        self._set_status("Memproses permintaan", AMBER)
        threading.Thread(target=self._answer_worker, args=(question,), daemon=True).start()

    def _complete_local_answer(self, answer: str):
        self.store.save_chat("assistant", answer)
        self._append_chat("K.A.I.", answer)
        self._set_status("Sistem siap", GREEN if self.assistant.api_ready else AMBER)
        self._speak(answer)

    def _answer_worker(self, question: str):
        answer = self.assistant.answer(question)
        self.store.save_chat("assistant", answer)
        self.root.after(0, lambda: self._finish_answer(answer))

    def _finish_answer(self, answer: str):
        if self._thinking_marker:
            self.chat_box.configure(state="normal")
            content = self.chat_box.get("1.0", "end-1c")
            marker = "K.A.I.  //\nSedang memproses permintaan Anda...\n\n"
            pos = content.rfind(marker)
            if pos >= 0:
                self.chat_box.delete(f"1.0+{pos}c", f"1.0+{pos + len(marker)}c")
            self.chat_box.configure(state="disabled")
            self._thinking_marker = False
        self._append_chat("K.A.I.", answer)
        self._set_status("Sistem siap", GREEN if self.assistant.api_ready else AMBER)
        self._speak(answer)

    # ------------------------------- Voice I/O --------------------------------
    def _speak(self, text: str):
        if not self.speak_enabled.get():
            return
        threading.Thread(target=self._speak_worker, args=(text,), daemon=True).start()

    @staticmethod
    def _speak_worker(text: str):
        try:
            import pyttsx3
            engine = pyttsx3.init()
            # Prefer an Indonesian Windows voice when one is installed.
            voices = engine.getProperty("voices") or []
            selected = None
            for voice in voices:
                data = f"{getattr(voice, 'id', '')} {getattr(voice, 'name', '')} {getattr(voice, 'languages', '')}".lower()
                if any(key in data for key in ("id-id", "id_id", "indonesian", "bahasa indonesia")):
                    selected = voice.id
                    break
            if selected:
                engine.setProperty("voice", selected)
            engine.setProperty("rate", 172)
            engine.setProperty("volume", 0.92)
            engine.say(text[:1600])
            engine.runAndWait()
            engine.stop()
        except Exception:
            # The text interface remains available if Windows has no working TTS engine.
            pass

    def listen(self):
        self._append_chat("SYSTEM", "MIKROFON AKTIF  ·  Silakan berbicara dalam Bahasa Indonesia.")
        self._set_status("Mendengarkan", CYAN)
        threading.Thread(target=self._listen_worker, daemon=True).start()

    def _listen_worker(self):
        try:
            import speech_recognition as sr
            recognizer = sr.Recognizer()
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio = recognizer.listen(source, timeout=7, phrase_time_limit=15)
            phrase = recognizer.recognize_google(audio, language="id-ID")
            self.root.after(0, lambda: self._put_recognized_text(phrase))
        except Exception as exc:
            message = (
                "Input suara tidak dapat dimulai. Periksa izin mikrofon, koneksi internet, "
                f"dan pemasangan paket audio. Detail: {exc}"
            )
            self.root.after(0, lambda: self._append_chat("K.A.I.", message))
            self.root.after(0, lambda: self._set_status("Sistem siap", GREEN if self.assistant.api_ready else AMBER))

    def _put_recognized_text(self, phrase: str):
        self.entry.delete(0, "end")
        self.entry.configure(fg=TEXT)
        self.entry.insert(0, phrase)
        self.send_message()

    # ---------------------------- Schedule manager ----------------------------
    def add_reminder_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("K.A.I. | Tambah Jadwal")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()
        win.geometry("440x510")

        tk.Label(win, text="TAMBAH JADWAL BARU", bg=PANEL, fg=CYAN,
                 font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=20, pady=(18, 3))
        tk.Label(win, text="Buat kegiatan, jadwal ujian, pengingat sholat, atau pengingat lainnya.", bg=PANEL,
                 fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", padx=20, pady=(0, 12))
        form = tk.Frame(win, bg=PANEL)
        form.pack(fill="both", expand=True, padx=20)

        title_var = tk.StringVar()
        kind_var = tk.StringVar(value="Kegiatan")
        date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        time_var = tk.StringVar(value="19:00")
        repeat_var = tk.BooleanVar(value=False)
        notes_var = tk.StringVar()

        def add_field(label, widget, row):
            tk.Label(form, text=label, bg=PANEL, fg=CYAN_SOFT,
                     font=("Segoe UI", 8, "bold")).grid(row=row, column=0, sticky="w", pady=(8, 4))
            widget.grid(row=row+1, column=0, sticky="ew")

        form.grid_columnconfigure(0, weight=1)
        add_field("NAMA KEGIATAN", ttk.Entry(form, textvariable=title_var), 0)
        kind_box = ttk.Combobox(form, textvariable=kind_var,
                                values=["Kegiatan", "Ujian", "Sholat", "Pengingat"], state="readonly")
        add_field("KATEGORI", kind_box, 2)
        add_field("TANGGAL  (YYYY-MM-DD)", ttk.Entry(form, textvariable=date_var), 4)
        add_field("WAKTU  (FORMAT 24 JAM, HH:MM)", ttk.Entry(form, textvariable=time_var), 6)
        add_field("CATATAN  (OPSIONAL)", ttk.Entry(form, textvariable=notes_var), 8)
        ttk.Checkbutton(form, text="Ulangi setiap hari", variable=repeat_var).grid(row=10, column=0, sticky="w", pady=13)

        def on_kind_change(_event=None):
            if kind_var.get() == "Sholat":
                repeat_var.set(True)
        kind_box.bind("<<ComboboxSelected>>", on_kind_change)

        def save():
            title = title_var.get().strip()
            if not title:
                messagebox.showwarning("Data belum lengkap", "Silakan masukkan nama kegiatan.", parent=win)
                return
            try:
                due = datetime.strptime(f"{date_var.get().strip()} {time_var.get().strip()}", "%Y-%m-%d %H:%M")
            except ValueError:
                messagebox.showerror("Format tidak sesuai", "Gunakan YYYY-MM-DD untuk tanggal dan HH:MM untuk waktu.", parent=win)
                return
            if due < datetime.now() - timedelta(minutes=1):
                if repeat_var.get():
                    while due <= datetime.now():
                        due += timedelta(days=1)
                else:
                    messagebox.showwarning("Waktu sudah lewat", "Silakan pilih tanggal dan waktu mendatang.", parent=win)
                    return
            self.store.add_reminder(title, kind_var.get(), due, repeat_var.get(), notes_var.get().strip())
            self.refresh_schedule()
            win.destroy()
            messagebox.showinfo("Tersimpan", f"'{title}' berhasil ditambahkan ke jadwal.", parent=self.root)

        ttk.Button(win, text="SIMPAN JADWAL", command=save, style="Accent.TButton").pack(fill="x", padx=20, pady=(10, 20))

    def _kind_label(self, kind: str) -> str:
        return {"Task": "Kegiatan", "Exam": "Ujian", "Prayer": "Sholat", "Reminder": "Pengingat"}.get(kind, kind)

    def refresh_schedule(self):
        if not hasattr(self, "schedule_list"):
            return
        self.schedule_list.delete(0, "end")
        rows = self.store.get_upcoming(limit=10)
        for row in rows:
            due = datetime.fromisoformat(row["due_at"])
            repeat = "  ↻" if row["repeat_daily"] else ""
            month_names = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
            self.schedule_list.insert("end", f"{due.day:02d} {month_names[due.month - 1]}  {due:%H:%M}   ·   {self._kind_label(row['kind'])}\n{row['title']}{repeat}")
        if not rows:
            self.schedule_list.insert("end", "Belum ada jadwal.\nPilih TAMBAH JADWAL untuk membuatnya.")

    # ------------------------------- Memory bank ------------------------------
    def memory_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("K.A.I. | Bank Ingatan")
        win.configure(bg=PANEL)
        win.geometry("560x400")
        win.transient(self.root)
        tk.Label(win, text="BANK INGATAN LOKAL", bg=PANEL, fg=CYAN,
                 font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(15, 4))
        tk.Label(win, text="Catatan disimpan di laptop ini dalam basis data SQLite lokal.", bg=PANEL,
                 fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", padx=16, pady=(0, 8))
        listbox = tk.Listbox(win, bg="#06111B", fg=TEXT, selectbackground="#17445C",
                             relief="flat", font=("Segoe UI", 9), highlightthickness=0)
        listbox.pack(fill="both", expand=True, padx=16, pady=5)
        rows = self.store.get_memories(limit=200)
        for row in rows:
            listbox.insert("end", f"#{row['id']}   {row['note']}")
        if not rows:
            listbox.insert("end", "Bank ingatan Anda masih kosong.")

        def delete_selected():
            selected = listbox.curselection()
            if not selected or not rows:
                return
            row = rows[selected[0]]
            self.store.delete_memory(row["id"])
            win.destroy()
            self.memory_dialog()

        bottom = tk.Frame(win, bg=PANEL)
        bottom.pack(fill="x", padx=16, pady=12)
        ttk.Button(bottom, text="HAPUS PILIHAN", command=delete_selected,
                   style="Kai.TButton").pack(side="left")
        ttk.Button(bottom, text="TUTUP", command=win.destroy,
                   style="Kai.TButton").pack(side="right")

    # ----------------------------- Notifications ------------------------------
    def check_reminders(self):
        try:
            due_rows = self.store.get_due()
            for row in due_rows:
                self.show_reminder(row)
                self.store.complete_reminder(row)
            if due_rows:
                self.refresh_schedule()
        finally:
            self.root.after(10000, self.check_reminders)

    def show_reminder(self, row):
        title = f"PENGINGAT K.A.I.  /  {self._kind_label(row['kind']).upper()}"
        message = row["title"]
        if row["notes"]:
            message += f"\n\n{row['notes']}"
        popup = tk.Toplevel(self.root)
        popup.title(title)
        popup.configure(bg=PANEL)
        popup.attributes("-topmost", True)
        popup.resizable(False, False)
        tk.Label(popup, text="NOTIFIKASI JADWAL", bg=PANEL, fg=CYAN,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=18, pady=(16, 6))
        tk.Label(popup, text=message, bg=PANEL, fg=TEXT, wraplength=340,
                 justify="left", font=("Segoe UI", 10)).pack(anchor="w", padx=18, pady=8)
        ttk.Button(popup, text="MENGERTI", command=popup.destroy,
                   style="Accent.TButton").pack(anchor="e", padx=18, pady=(8, 16))
        popup.geometry("390x190")
        popup.update_idletasks()
        x = self.root.winfo_x() + max(20, self.root.winfo_width() - popup.winfo_width() - 25)
        y = self.root.winfo_y() + 55
        popup.geometry(f"390x190+{x}+{y}")
        if self.speak_enabled.get():
            self._speak(f"Pengingat. {row['title']}. {row['notes']}")

    def toggle_topmost(self):
        self.always_on_top = bool(self.topmost_var.get())
        self.root.attributes("-topmost", self.always_on_top)


def main():
    root = tk.Tk()
    root.withdraw()
    gate = PasswordGate(root)
    root.wait_window(gate.window)
    if not gate.authenticated:
        root.destroy()
        return
    root.deiconify()
    KaiApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
