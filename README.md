# Freelance portfolio: React + FastAPI

A scroll-animated portfolio for photography, videography and editing.
React (Vite) draws the site. FastAPI serves your content, receives contact-form messages and powers a private `/admin` page where you upload your photos and videos.

```
portfolio-app/
  backend/    FastAPI: content, contact form, uploads, admin
  frontend/   React + Vite: the website and the /admin page
```

You need Python 3.10+ and Node 18+.

## 1. Run it on your computer

**Backend** (terminal 1)
```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
# open .env and set ADMIN_TOKEN to a long random password
uvicorn main:app --reload
```

**Frontend** (terminal 2)
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173 for the site and http://localhost:5173/admin for the admin page.

## 2. Add your own work (no code needed)

1. Go to `/admin` and enter your `ADMIN_TOKEN` as the password.
2. Fill in your name, email and social links.
3. Under **Hero collage**, upload 7 photos or short videos (the first is the centre card). Upload one for the small pill in the headline, and your portrait for the About section.
4. Under **Work**, edit each project, press **Upload** and choose a photo or video. Add, remove and reorder items. For videos, you can upload a thumbnail too.
5. Uploaded images are converted to WebP and resized to at most 1920 pixels wide. Videos are converted to H.264 MP4, scaled to at most 1080 pixels tall, and prepared for progressive playback. If ffmpeg is unavailable or encoding fails, videos under 50 MB are stored in their original format.
6. Edit **Services** and **Client reviews**, then press **Save changes**. Refresh the site to see it.

New admin uploads are stored in Supabase Storage in both local development and production; they are not written to the backend's local upload directory. Existing `/uploads/...` files remain available locally until you migrate them to Supabase. Text content and contact inquiries continue to use local JSON files when Supabase is not configured.

Tips: batch-compress photos and videos before uploading:
```bash
mkdir raw_media
# Copy .jpg, .jpeg, .png, .heic, .mp4, .mov, .mkv, or .webm files into raw_media/
python scripts/compress_local.py
```
The optimized results go to `web_ready/`. Install ffmpeg on your computer for video conversion. If ffmpeg is unavailable, the script preserves supported videos under 50 MB in their original container.
Videos encoded by this script are marked as optimized; uploading them through `/admin` preserves the MP4 without encoding it a second time.

## 3. Email contact form inquiries with Brevo

The backend sends inquiry notifications through Brevo's transactional email API over HTTPS, so it works on Render's free web service without SMTP ports. Brevo's Free plan currently includes 300 emails per day ([pricing](https://www.brevo.com/pricing/)).

1. Create a Brevo account, verify a sender address, and create an API key.
2. Set `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `BREVO_SENDER_NAME`, and `MAIL_TO` in `backend/.env` and in Render's environment settings. Keep the API key server-side; never put it in Vercel or frontend code.
3. Use the verified address for `BREVO_SENDER_EMAIL`. Free email domains such as Gmail may be rewritten by Brevo; authenticating a custom domain is recommended for a consistent sender address. Replies go to the client's submitted email address.

The backend saves inquiries first, then sends a notification. If Brevo is not configured or the API call fails, the inquiry is still saved in Supabase when configured, or locally in `backend/data/messages.jsonl` during development. The form allows 5 messages per hour per visitor to limit spam.

## 4. Deploy Vercel + Render with persistent data

The frontend is hosted on Vercel, the FastAPI API on Render, and portfolio content, inquiries, and uploaded media are stored in Supabase. The local `backend/data/` and `backend/uploads/` folders stay gitignored; do not commit secrets or large media files.

1. In Supabase, create a project and run `backend/supabase_schema.sql` in the SQL Editor. This creates the database tables and the public `portfolio-media` bucket, capped at 50 MB per object.
2. Copy `backend/.env.example` to `backend/.env` locally and set `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, and `SUPABASE_BUCKET` (default `portfolio-media`). Keep the service key private; never put it in frontend code or commit it. The legacy `SUPABASE_SERVICE_ROLE_KEY` variable remains supported.
3. Install backend requirements and migrate the current local content and all referenced media to Supabase:
```bash
cd backend
pip install -r requirements.txt
python migrate_cloud_storage.py
```
   The migration re-encodes referenced videos as H.264 MP4, preserving originals locally, and keeps each uploaded video below Supabase Free's per-file limit. It requires `ffmpeg` on the machine running the migration.
4. In Render, set the root directory to `backend`, build command to `pip install -r requirements.txt`, and start command to `uvicorn main:app --host 0.0.0.0 --port $PORT`. Add `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_BUCKET=portfolio-media`, `MAX_UPLOAD_MB=50`, `ADMIN_TOKEN`, and `CORS_ORIGINS` containing your Vercel production and preview origins.
5. In Vercel, set the root directory to `frontend`, build command to `npm run build`, output directory to `dist`, and `VITE_API_BASE_URL` to the Render service URL. Set it for both Production and Preview, then redeploy.
6. Check that the Render `/api/content` endpoint returns your portfolio data and that the media URLs load before using `/admin`.

Supabase Free includes 1 GB of file storage. The backend rejects source and optimized files over 50 MB (50,000,000 bytes). The migration compresses existing videos to stay within the bucket's per-file limit. Monitor total storage usage in Supabase after optimization.

The Render free service may sleep when idle, but Supabase keeps the portfolio data and media outside its temporary filesystem.

## Where things are

| To change | Edit |
| --- | --- |
| Photos, videos, text, services, reviews | `/admin` page |
| Colours | CSS variables at the top of `frontend/src/styles.css` |
| Headline, About and section wording | `frontend/src/App.jsx` |
| Scroll animations | `frontend/src/choreography.js` |
| API and email logic | `backend/main.py` |
