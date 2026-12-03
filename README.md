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

Uploaded files are stored in `backend/uploads/`. Your text content is stored in `backend/data/content.json`. Back up both folders.

Tips: use JPG or WebP photos under 500 KB each and MP4 (H.264) videos under 30 MB so the site stays fast.

## 3. Make the contact form email you

In `backend/.env`, fill in `SMTP_HOST`, `SMTP_USER`, `SMTP_PASS` and `MAIL_TO`.
For Gmail use `smtp.gmail.com`, port `587`, and a Google **app password** (not your normal password).
If SMTP is left empty, messages are saved to `backend/data/messages.jsonl` instead, so you never lose one.
The form allows 5 messages per hour per visitor to limit spam.

## 4. Put it online

Build the frontend once, then FastAPI serves everything from a single address:
```bash
cd frontend && npm run build
cd ../backend && uvicorn main:app --host 0.0.0.0 --port 8000
```
Deploy the whole project to any host that runs Python (Render, Railway, Fly.io, a VPS). Set the same variables from `.env` in the host's settings, and attach a persistent disk to `backend/uploads` and `backend/data` so your files survive restarts. Put it behind HTTPS (most hosts do this for you).

## Where things are

| To change | Edit |
| --- | --- |
| Photos, videos, text, services, reviews | `/admin` page |
| Colours | CSS variables at the top of `frontend/src/styles.css` |
| Headline, About and section wording | `frontend/src/App.jsx` |
| Scroll animations | `frontend/src/choreography.js` |
| API and email logic | `backend/main.py` |
