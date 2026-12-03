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
3. Under **Hero collage**, upload 7 photos or short videos (the first is the centre card). Upload one more for the small pill in the headline, and your portrait for the About section.
4. Under **Work**, edit each project, press **Upload** and choose a photo or video. Add, remove and reorder items. For videos, you can upload a thumbnail too.
5. Edit **Services** and **Client reviews**, then press **Save changes**. Refresh the site to see it.

In local development, uploads are stored in `backend/uploads/` and text content in `backend/data/content.json`. In the hosted setup below, media, portfolio content, and inquiries are stored in Supabase.

Tips: use JPG or WebP photos under 500 KB each and MP4 (H.264) videos under 30 MB so the site stays fast.

## 3. Email contact form inquiries with Brevo

The backend sends inquiry notifications through Brevo's transactional email API over HTTPS, so it works on Render's free web service without SMTP ports. Brevo's Free plan currently includes 300 emails per day ([pricing](https://www.brevo.com/pricing/)).

1. Create a Brevo account, verify a sender address, and create an API key.
2. Set `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `BREVO_SENDER_NAME`, and `MAIL_TO` in `backend/.env` and in Render's environment settings. Keep the API key server-side; never put it in Vercel or frontend code.
3. Use the verified address for `BREVO_SENDER_EMAIL`. Free email domains such as Gmail may be rewritten by Brevo; authenticating a custom domain is recommended for a consistent sender address. Replies go to the client's submitted email address.

The backend saves inquiries first, then sends a notification. If Brevo is not configured or the API call fails, the inquiry is still saved in Supabase when configured, or locally in `backend/data/messages.jsonl` during development. The form allows 5 messages per hour per visitor to limit spam.

## 4. Deploy Vercel + Render with persistent data

The frontend is hosted on Vercel, the FastAPI API on Render, and portfolio content, inquiries, and uploaded media are stored in Supabase. The local `backend/data/` and `backend/uploads/` folders stay gitignored; do not commit secrets or large media files.

1. In Supabase, create a project and run `backend/supabase_schema.sql` in the SQL Editor. This creates the database tables and the public `portfolio-media` bucket, capped at 50 MB per object.
2. Copy `backend/.env.example` to `backend/.env` locally and set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`. Keep the service-role key private; never put it in frontend code or commit it.
3. Install backend requirements and migrate the current local content and all referenced media to Supabase:
```bash
cd backend
pip install -r requirements.txt
python migrate_cloud_storage.py
```
   The migration re-encodes referenced videos as H.264 MP4, preserving originals locally, and keeps each uploaded video below Supabase Free's per-file limit. It requires `ffmpeg` on the machine running the migration.
4. In Render, set the root directory to `backend`, build command to `pip install -r requirements.txt`, and start command to `uvicorn main:app --host 0.0.0.0 --port $PORT`. Add `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `MAX_UPLOAD_MB=49`, `ADMIN_TOKEN`, and `CORS_ORIGINS` containing your Vercel production and preview origins.
5. In Vercel, set the root directory to `frontend`, build command to `npm run build`, output directory to `dist`, and `VITE_API_BASE_URL` to the Render service URL. Set it for both Production and Preview, then redeploy.
6. Check that the Render `/api/content` endpoint returns your portfolio data and that the media URLs load before using `/admin`.

Supabase Free includes 1 GB of file storage. The backend limits new hosted uploads to 49,000,000 bytes, and the migration compresses existing videos to stay within the bucket's 50 MB per-file limit. Monitor total storage usage in Supabase; the current local media set should remain below the 1 GB allowance after optimization.

The Render free service may sleep when idle, but Supabase keeps the portfolio data and media outside its temporary filesystem.

## Where things are

| To change | Edit |
| --- | --- |
| Photos, videos, text, services, reviews | `/admin` page |
| Colours | CSS variables at the top of `frontend/src/styles.css` |
| Headline, About and section wording | `frontend/src/App.jsx` |
| Scroll animations | `frontend/src/choreography.js` |
| API and email logic | `backend/main.py` |
