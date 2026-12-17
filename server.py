import base64
import json
import os
import re
import shutil
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
STUDENTS = os.path.join(ROOT, "students")
ATTENDANCE = os.path.join(ROOT, "attendance.json")
os.makedirs(STUDENTS, exist_ok=True)

def safe(text):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(text)).strip("_") or "student"

def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)

def write_image(path, data_url):
    with open(path, "wb") as f:
        f.write(base64.b64decode(data_url.split(",", 1)[1]))

def load_student(folder):
    path = os.path.join(STUDENTS, folder)
    data = read_json(os.path.join(path, "data.json"), None)
    if not data:
        return None
    thumb = os.path.join(path, "thumb.jpg")
    version = int(os.path.getmtime(thumb)) if os.path.exists(thumb) else 0
    return {
        "id": folder,
        "name": data.get("name", ""),
        "roll": data.get("roll", ""),
        "cls": data.get("cls", ""),
        "descs": data.get("descs", []),
        "photos": len([f for f in os.listdir(path) if f.startswith("photo_")]),
        "thumb": f"/students/{folder}/thumb.jpg?v={version}",
    }

def list_students():
    out = []
    for folder in sorted(os.listdir(STUDENTS)):
        if os.path.isdir(os.path.join(STUDENTS, folder)):
            s = load_student(folder)
            if s:
                out.append(s)
    return out

def save_student(body):
    name = str(body.get("name", "")).strip()
    roll = str(body.get("roll", "")).strip()
    cls = str(body.get("cls", "")).strip()
    if not name or not roll or not body.get("photo") or not body.get("desc"):
        raise ValueError("name, roll, photo and face data are required")

    folder, data = None, None
    for f in os.listdir(STUDENTS):  # same roll number = same student
        d = read_json(os.path.join(STUDENTS, f, "data.json"), None)
        if d and str(d.get("roll", "")).lower() == roll.lower():
            folder, data = f, d
            break
    if folder is None:
        base = f"{safe(roll)}_{safe(name)}"
        folder, n = base, 2
        while os.path.exists(os.path.join(STUDENTS, folder)):
            folder, n = f"{base}_{n}", n + 1
        data = {"name": name, "roll": roll, "cls": cls, "descs": []}

    path = os.path.join(STUDENTS, folder)
    os.makedirs(path, exist_ok=True)
    count = len([f for f in os.listdir(path) if f.startswith("photo_")]) + 1
    write_image(os.path.join(path, f"photo_{count}.jpg"), body["photo"])
    if body.get("thumb") and not os.path.exists(os.path.join(path, "thumb.jpg")):
        write_image(os.path.join(path, "thumb.jpg"), body["thumb"])

    data["name"] = name
    data["cls"] = cls or data.get("cls", "")
    data["descs"].append(body["desc"])
    write_json(os.path.join(path, "data.json"), data)
    return load_student(folder)

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_body(self):
        size = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(size) or b"{}")

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/students":
            return self.send_json(list_students())
        if path == "/api/attendance":
            return self.send_json(read_json(ATTENDANCE, []))
        super().do_GET()

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/students":
                return self.send_json(save_student(self.read_body()))
            if path == "/api/attendance":
                write_json(ATTENDANCE, self.read_body())
                return self.send_json({"ok": True})
        except Exception as e:
            return self.send_json({"error": str(e)}, 400)
        self.send_json({"error": "not found"}, 404)

    def do_DELETE(self):
        path = urlparse(self.path).path
        if path.startswith("/api/students/"):
            folder = unquote(path[len("/api/students/"):])
            target = os.path.join(STUDENTS, folder)
            if folder in os.listdir(STUDENTS) and os.path.isdir(target):
                shutil.rmtree(target)
                return self.send_json({"ok": True})
        self.send_json({"error": "not found"}, 404)

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Montfort Attendance Tracker is running.")
    print(f"Open http://localhost:{port} in Chrome or Edge.")
    print(f"Students are saved in: {STUDENTS}")
    print("Press Ctrl + C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")