import os
import shutil
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import yt_dlp

QUALITIES = {
    "Best (up to 1080p)": 1080,
    "720p": 720,
    "480p": 480,
    "Audio only (MP3)": None,
}


def app_dir():
    """Folder of the .exe when packaged, or of this script when run normally."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def find_ffmpeg():
    """Look for ffmpeg next to the app first, then on the system PATH."""
    if os.path.isfile(os.path.join(app_dir(), "ffmpeg.exe")):
        return app_dir()
    exe = shutil.which("ffmpeg")
    return os.path.dirname(exe) if exe else None


class QuietLogger:
    """Windowed apps have no console, so swallow yt-dlp's console output."""
    def debug(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("YT Video Downloader")
        self.geometry("560x270")
        self.resizable(False, False)

        self.folder = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Downloads"))
        self.quality = tk.StringVar(value="Best (up to 1080p)")

        pad = {"padx": 12, "pady": 6}
        ttk.Label(self, text="Video URL:").grid(row=0, column=0, sticky="w", **pad)
        self.url = ttk.Entry(self, width=58)
        self.url.grid(row=0, column=1, columnspan=2, sticky="we", **pad)

        ttk.Label(self, text="Quality:").grid(row=1, column=0, sticky="w", **pad)
        ttk.Combobox(self, textvariable=self.quality, values=list(QUALITIES),
                     state="readonly", width=22).grid(row=1, column=1, sticky="w", **pad)

        ttk.Label(self, text="Save to:").grid(row=2, column=0, sticky="w", **pad)
        ttk.Entry(self, textvariable=self.folder, width=46).grid(row=2, column=1, sticky="we", **pad)
        ttk.Button(self, text="Browse...", command=self.pick_folder).grid(row=2, column=2, **pad)

        self.button = ttk.Button(self, text="Download", command=self.start)
        self.button.grid(row=3, column=0, columnspan=3, pady=10)

        self.bar = ttk.Progressbar(self, length=520, maximum=100)
        self.bar.grid(row=4, column=0, columnspan=3, padx=12)
        self.status = ttk.Label(self, text="Ready.")
        self.status.grid(row=5, column=0, columnspan=3, padx=12, pady=6, sticky="w")

    def pick_folder(self):
        chosen = filedialog.askdirectory(initialdir=self.folder.get())
        if chosen:
            self.folder.set(chosen)

    def start(self):
        url = self.url.get().strip()
        if not url:
            messagebox.showwarning("Missing URL", "Please paste a video URL first.")
            return
        self.button.config(state="disabled")
        self.bar["value"] = 0
        self.status.config(text="Starting...")
        threading.Thread(target=self.worker, args=(url,), daemon=True).start()

    def hook(self, d):
        """Called by yt-dlp from the worker thread; hand UI updates to the main thread."""
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                pct = d["downloaded_bytes"] / total * 100
                self.after(0, lambda: (self.bar.config(value=pct),
                                       self.status.config(text=f"Downloading... {pct:.0f}%")))
        elif d["status"] == "finished":
            self.after(0, lambda: self.status.config(text="Processing (merging audio and video)..."))

    def worker(self, url):
        height = QUALITIES[self.quality.get()]
        ffmpeg_dir = find_ffmpeg()
        opts = {
            "outtmpl": os.path.join(self.folder.get(), "%(title)s.%(ext)s"),
            "progress_hooks": [self.hook],
            "logger": QuietLogger(),
            "noplaylist": True,
        }
        note = ""

        if height is None:  # audio only
            if not ffmpeg_dir:
                return self.finish(error="MP3 conversion needs FFmpeg. Install it first (winget install FFmpeg).")
            opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}]
        elif ffmpeg_dir:
            opts["format"] = (f"bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]"
                              f"/bestvideo[height<={height}]+bestaudio/best[height<={height}]/best")
            opts["merge_output_format"] = "mp4"
        else:
            opts["format"] = "best[ext=mp4]/best"
            note = " (FFmpeg not found, so quality is limited to about 360p)"
        if ffmpeg_dir:
            opts["ffmpeg_location"] = ffmpeg_dir

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            self.finish(success="Download complete!" + note)
        except Exception as e:
            self.finish(error=str(e))

    def finish(self, success=None, error=None):
        def update():
            self.button.config(state="normal")
            if error:
                self.status.config(text="Failed.")
                messagebox.showerror("Error", error)
            else:
                self.bar.config(value=100)
                self.status.config(text=success)
        self.after(0, update)


if __name__ == "__main__":
    App().mainloop()
