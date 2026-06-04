# FileShare — Deployment Guide

A simple file sharing app built with Django, MySQL (Aiven), and Cloudinary.

---

## Local Setup

### 1. Clone and install dependencies

```bash
git clone <your-repo>
cd fileshare
pip install -r requirements.txt
```

### 2. Create your `.env` file

```bash
cp .env.example .env
# Open .env and fill in your credentials
```

### 3. Run migrations

```bash
python manage.py migrate
```

### 4. Create a superuser (for admin panel)

```bash
python manage.py createsuperuser
```

### 5. Run the development server

```bash
python manage.py runserver
```

Visit `http://127.0.0.1:8000/`

---

## Cloudinary Setup

1. Sign up at [cloudinary.com](https://cloudinary.com) (free tier available)
2. From your Dashboard, copy:
   - **Cloud Name**
   - **API Key**
   - **API Secret**
3. Paste into `.env`

---

## Aiven MySQL Setup

1. Sign up at [aiven.io](https://aiven.io) (free trial available)
2. Create a **MySQL** service
3. From the service page, copy the connection details:
   - Host, Port, Database, Username, Password
4. Paste into `.env`
5. Aiven uses SSL — the settings.py `ssl` option handles this.
   If you get SSL errors, download the CA certificate from Aiven and set:
   ```python
   "OPTIONS": {"ssl": {"ca": "/path/to/ca.pem"}}
   ```

---

## Deploying to Render

### 1. Push your code to GitHub

```bash
git init
git add .
git commit -m "Initial commit"
git remote add origin <your-github-repo-url>
git push -u origin main
```

### 2. Create a new Web Service on Render

- Go to [render.com](https://render.com) → New → Web Service
- Connect your GitHub repo
- Set the following:
  - **Build Command:** `pip install -r requirements.txt`
  - **Start Command:** `gunicorn fileshare.wsgi:application`

### 3. Add environment variables in Render dashboard

Add all the variables from your `.env` file under **Environment → Environment Variables**.

Also add:
```
DJANGO_SETTINGS_MODULE=fileshare.settings
DEBUG=False
```

### 4. Run migrations on Render

In Render → your service → Shell:
```bash
python manage.py migrate
python manage.py createsuperuser
```

### 5. Collect static files (add to build command)

Update build command to:
```
pip install -r requirements.txt && python manage.py collectstatic --noinput
```

---

## Admin Panel

Visit `/admin/` and log in with your superuser credentials.

- View all uploads, file sizes, types, expiry dates
- Cloudinary URLs are **not** shown in admin (by design)
- Deleting a record from admin automatically deletes files from Cloudinary

---

## Interview Talking Points

**Why no login?**
The code acts as an access token. Code + optional password = lightweight two-factor access without requiring user accounts. Reduces friction for quick sharing.

**Why lazy deletion?**
No background workers needed. Files are deleted the moment someone tries to access an expired link. This keeps the architecture simple and hosting free (no cron job services needed).

**Why can Cloudinary see files?**
Known limitation for this version. In production, files would be encrypted client-side before upload so even the storage owner cannot read the contents. The architecture supports this upgrade — you'd just add an encryption step in the upload view without changing anything else.

**Why proxy downloads through Django?**
Cloudinary URLs are never exposed to the browser. This prevents anyone from sharing or bookmarking direct cloud links, and allows us to enforce expiry checks on every download.
