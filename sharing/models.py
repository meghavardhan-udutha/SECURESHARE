from django.db import models
from django.utils import timezone


class FileRecord(models.Model):
    """
    One record per upload session.
    Stores the access code, optional password, expiry, and uploader's notes.
    """

    # The short code used to retrieve this upload (e.g. "AB12CD")
    code = models.CharField(max_length=20, unique=True)

    # bcrypt hash of the password; null means no password was set
    password_hash = models.CharField(max_length=255, null=True, blank=True)

    # When this record (and its files) will become invalid
    expiry_date = models.DateTimeField()

    # When the upload happened
    upload_time = models.DateTimeField(default=timezone.now)

    # Optional message the uploader wants the receiver to see
    notes = models.TextField(null=True, blank=True)

    def __str__(self):
        return f"Record [{self.code}] expires {self.expiry_date.date()}"

    def is_expired(self):
        """Return True if the current time is past the expiry date."""
        return timezone.now() > self.expiry_date

    def is_password_protected(self):
        """Return True if a password was set for this record."""
        return self.password_hash is not None


class FileItem(models.Model):
    """
    One row per file within an upload session.
    A single FileRecord can have multiple FileItems.
    """

    # Which upload session this file belongs to
    record = models.ForeignKey(FileRecord, on_delete=models.CASCADE, related_name="files")

    # The original filename as uploaded by the user
    original_name = models.CharField(max_length=255)

    # File size in bytes, stored for admin display
    file_size = models.PositiveBigIntegerField()

    # MIME type of the file (e.g. "application/pdf")
    file_type = models.CharField(max_length=100)

    # Cloudinary public ID — used to build the download URL and delete the file
    cloudinary_id = models.CharField(max_length=255)

    # When this individual file was uploaded
    uploaded_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.original_name} (record: {self.record.code})"

    def get_size_display(self):
    # Handle case where file_size was not saved properly
        if not self.file_size:
            return "Unknown"
        
        size = self.file_size
        
        if size < 1024:
            return f"{size} B"
        elif size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        else:
            return f"{size / (1024 * 1024):.1f} MB"
