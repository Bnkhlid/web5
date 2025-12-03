import os
import threading
import uuid
from flask import Flask, render_template, request, jsonify, send_from_directory
import yt_dlp

app = Flask(__name__, static_folder="static", template_folder="templates")

# مكان حفظ التحميلات داخل الحاوية
DOWNLOAD_DIR = os.environ.get("DOWNLOAD_DIR", "/app/downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# حالات المهام (in-memory). مناسبة للبداية. للتشغيل الإنتاجي - استبدل بقاعدة بيانات + task queue.
jobs = {}

def human_safe_filename(name: str) -> str:
    return "".join(c if c.isalnum() or c in " ._-()" else "_" for c in name)[:200]

def create_progress_hook(job_id):
    def hook(d):
        job = jobs.get(job_id)
        if not job:
            return
        status = d.get('status')
        if status == 'downloading':
            total = d.get('total_bytes', 0) or d.get('total_bytes_estimate', 0) or 0
            downloaded = d.get('downloaded_bytes', 0) or 0
            percent = 0.0
            if total:
                percent = downloaded / total
            job.update({
                "state": "downloading",
                "progress": round(percent * 100, 1),
                "info": d.get('eta') or ""
            })
        elif status == 'finished':
            job.update({
                "state": "processing",
                "progress": 100.0,
                "info": "Finishing..."
            })
        elif status == 'error':
            job.update({"state": "error", "info": str(d)})
    return hook

def run_download(job_id, url, fmt, headers=None):
    try:
        outtmpl = os.path.join(DOWNLOAD_DIR, "%(title)s.%(ext)s")
        ydl_opts = {
            "format": fmt,
            "outtmpl": outtmpl,
            "merge_output_format": "mp4",
            "progress_hooks": [create_progress_hook(job_id)],
            "quiet": True,
            "noplaylist": False,
        }
        if headers:
            ydl_opts["http_headers"] = headers

        jobs[job_id].update({"state": "starting", "progress": 0, "info": "Preparing download..."})
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)

        # determine output filename
        title = info.get("title") or str(uuid.uuid4())
        ext = info.get("ext") or "mp4"
        filename = human_safe_filename(f"{title}.{ext}")
        # try to find the saved file (yt-dlp usually saves as title.ext)
        saved_path = None
        # search by prefix
        for f in os.listdir(DOWNLOAD_DIR):
            if f.startswith(title) or f == filename:
                saved_path = f
                break

        if not saved_path:
            # fallback: list newest file
            files = sorted(
                [f for f in os.listdir(DOWNLOAD_DIR)],
                key=lambda x: os.path.getmtime(os.path.join(DOWNLOAD_DIR, x)),
                reverse=True
            )
            saved_path = files[0] if files else None

        if saved_path:
            jobs[job_id].update({"state": "finished", "progress": 100.0, "file": saved_path, "info": "Ready"})
        else:
            jobs[job_id].update({"state": "error", "info": "Downloaded but couldn't find output file."})
    except Exception as e:
        jobs[job_id].update({"state": "error", "info": str(e)})

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/start", methods=["POST"])
def start():
    data = request.json or {}
    url = data.get("url", "").strip()
    quality = data.get("quality", "high")
    if not url:
        return jsonify({"ok": False, "error": "Empty URL"}), 400

    # format selection
    if quality == "high":
        fmt = "bestvideo+bestaudio/best"
    elif quality == "medium":
        fmt = "bv[height<=720]+ba/best[height<=720]"
    elif quality == "low":
        fmt = "worst"
    else:
        fmt = "bestaudio"

    job_id = str(uuid.uuid4())
    jobs[job_id] = {"state": "queued", "progress": 0, "info": "Queued", "file": None, "url": url}

    # TikTok tweaks if needed
    headers = None
    if "tiktok.com" in url or "vm.tiktok.com" in url:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
            "Referer": "https://www.tiktok.com/"
        }

    thread = threading.Thread(target=run_download, args=(job_id, url, fmt, headers), daemon=True)
    thread.start()

    return jsonify({"ok": True, "job_id": job_id})

@app.route("/status/<job_id>")
def status(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify({"ok": False, "error": "Job not found"}), 404
    return jsonify({"ok": True, **job})

@app.route("/file/<job_id>")
def file_download(job_id):
    job = jobs.get(job_id)
    if not job or not job.get("file"):
        return jsonify({"ok": False, "error": "File not ready"}), 404
    filename = job["file"]
    # safe send
    return send_from_directory(DOWNLOAD_DIR, filename, as_attachment=True)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))