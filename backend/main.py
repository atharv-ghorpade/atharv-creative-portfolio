"""FastAPI backend: serves site content, handles the contact form, and powers the /admin page."""
import json, logging, mimetypes, os, re, secrets, shutil, smtplib, time, uuid
from collections import defaultdict
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, HttpUrl
from storage import (
    StorageConfigurationError,
    cloud_storage_is_configured,
    get_supabase_client,
    upload_to_r2,
)

load_dotenv()
BASE = Path(__file__).parent
DATA, UPLOADS = BASE / "data", BASE / "uploads"
DIST = BASE.parent / "frontend" / "dist"
DATA.mkdir(exist_ok=True); UPLOADS.mkdir(exist_ok=True)
CONTENT = DATA / "content.json"
ALLOWED = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".mp4", ".webm", ".mov"}
MAX_BYTES = int(os.getenv("MAX_UPLOAD_MB", "300")) * 1024 * 1024
logger = logging.getLogger(__name__)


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


def normalize_content(content: dict) -> dict:
    content["hero_ar"] = (content.get("hero_ar") or []) + ["4/5"] * 7
    content["hero_ar"] = content["hero_ar"][:7]
    content.setdefault("silhouette", content.get("about_card_photo", ""))
    content.setdefault("silhouette_mode", "portrait")
    return content


def load() -> dict:
    if not CONTENT.exists():
        CONTENT.write_text((BASE / "default_content.json").read_text())
    return normalize_content(json.loads(CONTENT.read_text()))


def need_admin(token: str | None):
    expected = os.getenv("ADMIN_TOKEN", "")
    if not expected:
        raise HTTPException(503, "Admin is disabled. Set ADMIN_TOKEN in backend/.env")
    if not token or not secrets.compare_digest(token, expected):
        raise HTTPException(401, "Wrong admin token")


@app.get("/api/content")
def get_content():
    try:
        client = get_supabase_client() if cloud_storage_is_configured() else None
        if client is None:
            return load()
        result = client.table("portfolio_content").select("payload").eq("id", "main").limit(1).execute()
        rows = result.data or []
        if not rows:
            raise HTTPException(503, "Portfolio content is not initialized in Supabase")
        return normalize_content(rows[0]["payload"])
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Could not load portfolio content")
        raise HTTPException(503, "Could not load portfolio content") from exc


@app.put("/api/admin/content")
def put_content(c: Content, x_admin_token: str | None = Header(default=None)):
    need_admin(x_admin_token)
    c.hero = (c.hero + [""] * 7)[:7]
    c.hero_ar = (c.hero_ar + ["4/5"] * 7)[:7]
    c.pills = (c.pills + [""] * 2)[:2]
    payload = c.model_dump(mode="json")
    try:
        client = get_supabase_client() if cloud_storage_is_configured() else None
        if client is None:
            CONTENT.write_text(json.dumps(payload, indent=2))
        else:
            client.table("portfolio_content").upsert({
                "id": "main",
                "payload": payload,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }).execute()
    except Exception as exc:
        logger.exception("Could not save portfolio content")
        raise HTTPException(503, "Could not save portfolio content") from exc
    return {"ok": True}


@app.post("/api/admin/upload")
async def upload(file: UploadFile = File(...), x_admin_token: str | None = Header(default=None)):
    need_admin(x_admin_token)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(400, f"File type not allowed. Use: {', '.join(sorted(ALLOWED))}")
    try:
        cloud_enabled = cloud_storage_is_configured()
    except StorageConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc

    file.file.seek(0, os.SEEK_END)
    size = file.file.tell()
    file.file.seek(0)
    if size > MAX_BYTES:
        raise HTTPException(413, "File is too large")

    name = f"{uuid.uuid4().hex[:12]}{ext}"
    try:
        if cloud_enabled:
            content_type = file.content_type or mimetypes.guess_type(name)[0] or "application/octet-stream"
            return {"url": upload_to_r2(file.file, name, content_type)}
        with open(UPLOADS / name, "wb") as out:
            shutil.copyfileobj(file.file, out, length=1024 * 1024)
        return {"url": f"/uploads/{name}"}
    except Exception as exc:
        logger.exception("Could not store uploaded media")
        raise HTTPException(502, "Could not store uploaded media") from exc


hits: dict[str, list[float]] = defaultdict(list)


def save_inquiry(m: Contact, now: float) -> str:
    payload = {
        "name": m.name,
        "email": m.email,
        "phone": m.phone,
        "service": m.service,
        "reference_url": str(m.reference_url) if m.reference_url else None,
        "message": m.message,
    }
    client = get_supabase_client() if cloud_storage_is_configured() else None
    if client is not None:
        client.table("inquiries").insert(payload).execute()
        return "supabase"
    with open(DATA / "messages.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": now, **payload}) + "\n")
    return "local"


@app.post("/api/contact")
def contact(m: Contact, request: Request):
    ip, now = request.client.host if request.client else "?", time.time()
    hits[ip] = [t for t in hits[ip] if now - t < 3600]
    if len(hits[ip]) >= 5:
        raise HTTPException(429, "Too many messages. Please try again later.")
    hits[ip].append(now)

    try:
        stored_in = save_inquiry(m, now)
    except Exception as exc:
        logger.exception("Could not save client inquiry")
        raise HTTPException(503, "Could not save your inquiry") from exc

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
            logger.exception("Inquiry saved but email notification failed")
            return {"ok": True, "delivery": "saved", "email_notification": "failed", "stored_in": stored_in}
        return {"ok": True, "delivery": "email", "email_notification": "sent", "stored_in": stored_in}
    return {"ok": True, "delivery": "saved", "email_notification": "not_configured", "stored_in": stored_in}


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
