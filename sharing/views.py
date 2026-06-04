"""
views.py — File Sharing App

# WHY NO AUTH: Code acts as access token. Code + password = lightweight 2-factor access.
# WHY LAZY DELETE: No background workers needed. Cleanup happens on access. Keeps hosting free.
# WHY CLOUDINARY VISIBLE: Known limitation. Production fix = encrypt before upload.
"""

import os
import random
import string
import requests
import bcrypt
import cloudinary
import cloudinary.uploader
import cloudinary.api

from datetime import timedelta
from django.conf import settings
from django.http import HttpResponse, StreamingHttpResponse
from django.shortcuts import render, redirect
from django.utils import timezone

from .models import FileRecord, FileItem


# ── Cloudinary config (called once when Django starts) ──────────────────────
cloudinary.config(
    cloud_name=settings.CLOUDINARY_CLOUD_NAME,
    api_key=settings.CLOUDINARY_API_KEY,
    api_secret=settings.CLOUDINARY_API_SECRET,
)

# Files we allow to be uploaded (by extension)
ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp",
                      ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
                      ".zip", ".txt"}

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB in bytes


# ── Helper: generate a random 6-character code ──────────────────────────────
def generate_code():
    """Return a random 6-character uppercase alphanumeric string."""
    characters = string.ascii_uppercase + string.digits
    return "".join(random.choices(characters, k=6))


# ── Helper: check if a file extension is allowed ────────────────────────────
def is_allowed_file(filename):
    """Return True if the file's extension is in our allowed list."""
    _, extension = os.path.splitext(filename.lower())
    return extension in ALLOWED_EXTENSIONS


# ── Helper: delete all Cloudinary files for a FileRecord ────────────────────
def delete_cloudinary_files(file_record):
    """Delete every file in Cloudinary that belongs to this record."""
    for file_item in file_record.files.all():
        try:
            # Use resource_type="raw" for non-image files; "image" for images
            cloudinary.uploader.destroy(file_item.cloudinary_id, resource_type="raw")
        except Exception:
            # If Cloudinary deletion fails, we still delete the DB record
            pass


# ── Helper: delete expired record from Cloudinary and DB ────────────────────
def delete_expired_record(file_record):
    """Remove all Cloudinary files then delete the DB record."""
    delete_cloudinary_files(file_record)
    file_record.delete()


# ── View 1: Upload page ──────────────────────────────────────────────────────
def upload_page(request):
    """
    GET:  Show the upload form.
    POST: Validate files, upload to Cloudinary, save metadata to DB.
          Show the generated code to the user on success.
    """
    if request.method == "GET":
        return render(request, "sharing/upload.html")

    # ── Collect form data ──
    uploaded_files = request.FILES.getlist("files")
    custom_code = request.POST.get("code", "").strip().upper()
    password = request.POST.get("password", "").strip()
    notes = request.POST.get("notes", "").strip()
    expiry_days_str = request.POST.get("expiry_days", "3")

    # ── Validate: at least one file required ──
    if not uploaded_files:
        return render(request, "sharing/upload.html", {"error": "Please select at least one file."})

    # ── Validate expiry days ──
    try:
        expiry_days = int(expiry_days_str)
        if expiry_days < 1 or expiry_days > 30:
            raise ValueError
    except ValueError:
        return render(request, "sharing/upload.html", {"error": "Expiry must be between 1 and 30 days."})

    # ── Validate each file ──
    for f in uploaded_files:
        if not is_allowed_file(f.name):
            return render(request, "sharing/upload.html",
                          {"error": f"File type not allowed: {f.name}"})
        if f.size > MAX_FILE_SIZE:
            return render(request, "sharing/upload.html",
                          {"error": f"File too large (max 50 MB): {f.name}"})

    # ── Decide on the access code ──
    if custom_code:
        # Check if custom code is already taken
        if FileRecord.objects.filter(code=custom_code).exists():
            return render(request, "sharing/upload.html",
                          {"error": f"Code '{custom_code}' is already in use. Try another."})
        final_code = custom_code
    else:
        # Generate a unique random code
        final_code = generate_code()
        while FileRecord.objects.filter(code=final_code).exists():
            final_code = generate_code()

    # ── Hash the password if one was provided ──
    hashed_password = None
    if password:
        hashed_password = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    # ── Calculate expiry timestamp ──
    expiry_date = timezone.now() + timedelta(days=expiry_days)

    # ── Create the FileRecord in the database ──
    file_record = FileRecord.objects.create(
        code=final_code,
        password_hash=hashed_password,
        expiry_date=expiry_date,
        notes=notes if notes else None,
    )

    # ── Upload each file to Cloudinary and save a FileItem ──
    for f in uploaded_files:
        # Upload with resource_type="raw" so all file types are accepted
        upload_result = cloudinary.uploader.upload(
            f,
            resource_type="raw",
            folder="fileshare",
            use_filename=True,
            unique_filename=True,
        )

        FileItem.objects.create(
            record=file_record,
            original_name=f.name,
            file_size=f.size,
            file_type=f.content_type or "application/octet-stream",
            cloudinary_id=upload_result["public_id"],
        )

    # ── Show success page with the code ──
    return render(request, "sharing/upload_success.html", {
        "code": final_code,
        "expiry_days": expiry_days,
    })


# ── View 2: Retrieve page ────────────────────────────────────────────────────
def retrieve_page(request):
    """
    GET:  Show the code entry form.
    POST: Look up the code, check expiry, check password, show files.
    """
    if request.method == "GET":
        return render(request, "sharing/retrieve.html")

    # ── Get the code from form ──
    code = request.POST.get("code", "").strip().upper()
    password_attempt = request.POST.get("password", "").strip()

    # ── Look up the record ──
    try:
        file_record = FileRecord.objects.get(code=code)
    except FileRecord.DoesNotExist:
        return render(request, "sharing/retrieve.html", {"error": "No files found for that code."})

    # ── Lazy deletion: check expiry right now ──
    if file_record.is_expired():
        delete_expired_record(file_record)
        return render(request, "sharing/expired.html")

    # ── If password protected, verify it ──
    if file_record.is_password_protected():
        if not password_attempt:
            # Show the form again but with the password field visible
            return render(request, "sharing/retrieve.html", {
                "needs_password": True,
                "code": code,
            })
        # Check the submitted password against the stored hash
        password_correct = bcrypt.checkpw(
            password_attempt.encode("utf-8"),
            file_record.password_hash.encode("utf-8"),
        )
        if not password_correct:
            return render(request, "sharing/retrieve.html", {
                "needs_password": True,
                "code": code,
                "error": "Incorrect password.",
            })

    # ── All checks passed — show the files ──
    files = file_record.files.all()
    return render(request, "sharing/file_list.html", {
        "file_record": file_record,
        "files": files,
    })


# ── View 3: Download a single file ──────────────────────────────────────────
def download_file(request, file_item_id):
    """
    Proxy the file download through Django.
    The Cloudinary URL is never exposed to the browser.
    """
    # ── Fetch the file item from DB ──
    try:
        file_item = FileItem.objects.get(id=file_item_id)
    except FileItem.DoesNotExist:
        return HttpResponse("File not found.", status=404)

    # ── Check if the parent record has expired ──
    if file_item.record.is_expired():
        delete_expired_record(file_item.record)
        return render(request, "sharing/expired.html")

    # ── Build the Cloudinary download URL server-side ──
    cloudinary_url = cloudinary.utils.cloudinary_url(
        file_item.cloudinary_id,
        resource_type="raw",
        sign_url=True,
        attachment=True,
    )[0]

    # ── Stream the file from Cloudinary to the user ──
    cloudinary_response = requests.get(cloudinary_url, stream=True)

    # ── Send the file as a streamed response ──
    django_response = StreamingHttpResponse(
        cloudinary_response.iter_content(chunk_size=8192),
        content_type=file_item.file_type,
    )
    django_response["Content-Disposition"] = f'attachment; filename="{file_item.original_name}"'
    return django_response
