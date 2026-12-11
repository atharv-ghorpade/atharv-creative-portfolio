"""FastAPI backend: serves site content, handles the contact form, and powers the /admin page."""
import json, logging, mimetypes, os, re, secrets, time, urllib.request, uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import UnidentifiedImageError
from pydantic import BaseModel, Field, HttpUrl
from media_optimizer import compress_image, compress_video, is_optimized_video
from storage import (
    SUPABASE_FREE_MAX_FILE_BYTES,
    StorageConfigurationError,
    get_supabase_client,
    supabase_is_configured,
    upload_to_supabase,
)

load_dotenv()
BASE = Path(__file__).parent
DATA, UPLOADS = BASE / "data", BASE / "uploads"
DIST = BASE.parent / "frontend" / "dist"
DATA.mkdir(exist_ok=True); UPLOADS.mkdir(exist_ok=True)
CONTENT = DATA / "content.json"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".heic"}
VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov", ".mkv"}
ALLOWED = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS
MAX_BYTES = min(
    int(os.getenv("MAX_UPLOAD_MB", "50")) * 1_000_000,
    SUPABASE_FREE_MAX_FILE_BYTES,
)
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
        client = get_supabase_client() if supabase_is_configured() else None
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
        client = get_supabase_client() if supabase_is_configured() else None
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
    original_ext = Path(file.filename or "").suffix.lower()
    if original_ext not in ALLOWED:
        raise HTTPException(400, f"File type not allowed. Use: {', '.join(sorted(ALLOWED))}")

    file.file.seek(0, os.SEEK_END)
    size = file.file.tell()
    file.file.seek(0)
    max_bytes = min(MAX_BYTES, SUPABASE_FREE_MAX_FILE_BYTES)
    if size > max_bytes:
        raise HTTPException(413, "File is too large; uploads must be 50 MB or smaller")

    is_image = original_ext in IMAGE_EXTENSIONS
    expected_type = "image" if is_image else "video"
    supplied_type = (file.content_type or "").lower()
    if supplied_type and not supplied_type.startswith(f"{expected_type}/"):
        raise HTTPException(400, f"File extension and content type do not match ({expected_type} expected)")
    try:
        client = get_supabase_client()
    except StorageConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    if client is None:
        raise HTTPException(503, "Configure Supabase Storage before uploading media")

    try:
        file_bytes = await file.read()
        if is_image:
            optimized_bytes, content_type, ext = compress_image(file_bytes)
        elif is_optimized_video(file_bytes):
            optimized_bytes, content_type, ext = file_bytes, "video/mp4", ".mp4"
        else:
            optimized_bytes, content_type, ext = compress_video(file_bytes)
            if optimized_bytes is file_bytes:
                content_type = supplied_type or mimetypes.guess_type(file.filename or "")[0] or "application/octet-stream"
                ext = original_ext
        if len(optimized_bytes) > MAX_BYTES:
            raise HTTPException(413, "Compressed file is too large; uploads must be 50 MB or smaller")
        name = f"uploads/{uuid.uuid4().hex}{ext}"
        return {"url": upload_to_supabase(optimized_bytes, name, content_type)}
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(400, f"Could not process uploaded media: {exc}") from exc
    except Exception as exc:
        logger.exception("Could not store uploaded media")
        raise HTTPException(502, "Could not store uploaded media") from exc


def send_brevo_email(m: Contact, recipient: str, api_key: str, sender_email: str, sender_name: str):
    payload = {
        "sender": {"name": sender_name, "email": sender_email},
        "to": [{"email": recipient}],
        "replyTo": {"name": m.name, "email": m.email},
        "subject": "Enquiry: " + re.sub(r"[\r\n]+", " ", m.service or "General"),
        "textContent": (
            f"From: {m.name} <{m.email}>\n"
            f"Phone/WhatsApp: {m.phone or 'Not provided'}\n"
            f"Service: {m.service}\n"
            f"Inspiration reference: {m.reference_url or 'Not provided'}\n\n"
            f"{m.message}"
        ),
    }
    request = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "api-key": api_key,
            "content-type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        if not 200 <= response.status < 300:
            raise RuntimeError(f"Brevo returned HTTP {response.status}")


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
    client = get_supabase_client() if supabase_is_configured() else None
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

    api_key = os.getenv("BREVO_API_KEY", "").strip()
    if api_key:
        recipient = os.getenv("MAIL_TO", "").strip()
        sender_email = os.getenv("BREVO_SENDER_EMAIL", "").strip()
        if not recipient or not sender_email:
            logger.error("Brevo email notification is incompletely configured")
            return {"ok": True, "delivery": "saved", "email_notification": "failed", "stored_in": stored_in}
        try:
            send_brevo_email(
                m,
                recipient,
                api_key,
                sender_email,
                os.getenv("BREVO_SENDER_NAME", "Portfolio enquiries").strip(),
            )
        except Exception:
            logger.exception("Inquiry saved but Brevo email notification failed")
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
