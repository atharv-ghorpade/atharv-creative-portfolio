"""FastAPI backend: serves site content, handles the contact form, and powers the /admin page."""
import json, os, re, secrets, smtplib, time, uuid
from collections import defaultdict
from email.message import EmailMessage
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, HttpUrl

load_dotenv()
BASE = Path(__file__).parent
DATA, UPLOADS = BASE / "data", BASE / "uploads"
DIST = BASE.parent / "frontend" / "dist"
DATA.mkdir(exist_ok=True); UPLOADS.mkdir(exist_ok=True)
CONTENT = DATA / "content.json"
ALLOWED = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".mp4", ".webm", ".mov"}
MAX_BYTES = int(os.getenv("MAX_UPLOAD_MB", "300")) * 1024 * 1024


class Social(BaseModel): ig: str = ""; yt: str = ""; vm: str = ""
class Work(BaseModel): t: str; d: str = ""; type: str = "image"; src: str = ""; poster: str = ""; ar: str = "4/5"
class Service(BaseModel): n: str; d: str = ""
class Review(BaseModel): n: str; h: str = ""; t: str
class Content(BaseModel):
    name: str; email: str; social: Social; hero: list[str]; pills: list[str]; about: str = ""
    work: list[Work]; services: list[Service]; reviews: list[Review]
    hero_ar: list[str] = Field(default_factory=lambda: ["4/5"] * 7)
    silhouette: str = ""
    silhouette_mode: Literal["portrait", "cutout"] = "portrait"
class Contact(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    phone: str = Field(default="", max_length=40)
    reference_url: HttpUrl | None = None
    service: str = Field(default="", max_length=100)
    message: str = Field(min_length=5, max_length=5000)


app = FastAPI(title="Portfolio API")
cors_origins = [origin.strip().rstrip("/") for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip()]
if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Content-Type", "X-Admin-Token"],
    )


def load() -> dict:
    if not CONTENT.exists():
        CONTENT.write_text((BASE / "default_content.json").read_text())
    content = json.loads(CONTENT.read_text())
    content["hero_ar"] = (content.get("hero_ar") or []) + ["4/5"] * 7
    content["hero_ar"] = content["hero_ar"][:7]
    content.setdefault("silhouette", content.get("about_card_photo", ""))
    content.setdefault("silhouette_mode", "portrait")
    return content


def need_admin(token: str | None):
    expected = os.getenv("ADMIN_TOKEN", "")
    if not expected:
        raise HTTPException(503, "Admin is disabled. Set ADMIN_TOKEN in backend/.env")
    if not token or not secrets.compare_digest(token, expected):
        raise HTTPException(401, "Wrong admin token")


@app.get("/api/content")
def get_content():
    return load()


@app.put("/api/admin/content")
def put_content(c: Content, x_admin_token: str | None = Header(default=None)):
    need_admin(x_admin_token)
    c.hero = (c.hero + [""] * 7)[:7]
    c.hero_ar = (c.hero_ar + ["4/5"] * 7)[:7]
    c.pills = (c.pills + [""] * 2)[:2]
    CONTENT.write_text(c.model_dump_json(indent=2))
    return {"ok": True}


@app.post("/api/admin/upload")
async def upload(file: UploadFile = File(...), x_admin_token: str | None = Header(default=None)):
    need_admin(x_admin_token)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(400, f"File type not allowed. Use: {', '.join(sorted(ALLOWED))}")
    name, size = f"{uuid.uuid4().hex[:12]}{ext}", 0
    with open(UPLOADS / name, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_BYTES:
                out.close(); (UPLOADS / name).unlink(missing_ok=True)
                raise HTTPException(413, "File is too large")
            out.write(chunk)
    return {"url": f"/uploads/{name}"}


hits: dict[str, list[float]] = defaultdict(list)


@app.post("/api/contact")
def contact(m: Contact, request: Request):
    ip, now = request.client.host if request.client else "?", time.time()
    hits[ip] = [t for t in hits[ip] if now - t < 3600]
    if len(hits[ip]) >= 5:
        raise HTTPException(429, "Too many messages. Please try again later.")
    hits[ip].append(now)

    host, to = os.getenv("SMTP_HOST"), os.getenv("MAIL_TO")
    if host and to:
        msg = EmailMessage()
        msg["Subject"] = "Enquiry: " + re.sub(r"[\r\n]+", " ", m.service or "General")
        msg["From"], msg["To"], msg["Reply-To"] = os.getenv("SMTP_USER", to), to, m.email
        msg.set_content(
            f"From: {m.name} <{m.email}>\n"
            f"Phone/WhatsApp: {m.phone or 'Not provided'}\n"
            f"Service: {m.service}\n"
            f"Inspiration reference: {m.reference_url or 'Not provided'}\n\n"
            f"{m.message}"
        )
        try:
            with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=15) as s:
                s.starttls(); s.login(os.getenv("SMTP_USER", ""), os.getenv("SMTP_PASS", "")); s.send_message(msg)
        except Exception:
            raise HTTPException(502, "Could not send the email right now")
        return {"ok": True, "delivery": "email"}
    with open(DATA / "messages.jsonl", "a") as f:
        f.write(json.dumps({"at": now, **m.model_dump(mode="json")}) + "\n")
    return {"ok": True, "delivery": "saved"}


app.mount("/uploads", StaticFiles(directory=UPLOADS), name="uploads")


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    f = (DIST / path).resolve()
    if DIST.exists() and f.is_file() and DIST.resolve() in f.parents:
        return FileResponse(f)
    if (DIST / "index.html").exists():
        return FileResponse(DIST / "index.html")
    raise HTTPException(404, "Frontend not built yet. Use the Vite dev server, or run `npm run build`.")
