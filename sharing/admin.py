from django.contrib import admin
from django.db.models.signals import post_delete
from django.dispatch import receiver

import cloudinary
import cloudinary.uploader

from .models import FileRecord, FileItem


# ── Signal: when a FileItem is deleted from admin, remove it from Cloudinary ──
@receiver(post_delete, sender=FileItem)
def delete_file_from_cloudinary(sender, instance, **kwargs):
    """
    Automatically called when a FileItem is deleted.
    Removes the corresponding file from Cloudinary.
    """
    try:
        cloudinary.uploader.destroy(instance.cloudinary_id, resource_type="raw")
    except Exception:
        # Log but don't crash if Cloudinary deletion fails
        pass


# ── FileItem inline: show files inside a FileRecord in admin ──
class FileItemInline(admin.TabularInline):
    model = FileItem
    # Admin can see these fields but NOT cloudinary_id (hides the URL)
    fields = ("original_name", "file_size_display", "file_type", "uploaded_at")
    readonly_fields = ("original_name", "file_size_display", "file_type", "uploaded_at")
    extra = 0  # Don't show empty extra rows

    def file_size_display(self, obj):
        """Show human-readable file size."""
        return obj.get_size_display()
    file_size_display.short_description = "Size"


@admin.register(FileRecord)
class FileRecordAdmin(admin.ModelAdmin):
    """Admin view for upload sessions."""

    # Columns shown in the list view
    list_display = ("code", "upload_time", "expiry_date", "is_password_protected", "file_count")

    # Fields that cannot be edited
    readonly_fields = ("code", "upload_time", "password_protected_display")

    # NOTE: cloudinary_id is intentionally not shown here
    fields = ("code", "upload_time", "expiry_date", "notes", "password_protected_display")

    # Show files inside the record detail view
    inlines = [FileItemInline]

    def is_password_protected(self, obj):
        """Show Yes/No for password protection in list."""
        return "Yes" if obj.is_password_protected() else "No"
    is_password_protected.short_description = "Password Protected"

    def password_protected_display(self, obj):
        return "Yes" if obj.is_password_protected() else "No"
    password_protected_display.short_description = "Password Protected"

    def file_count(self, obj):
        """Show how many files are in this record."""
        return obj.files.count()
    file_count.short_description = "Files"
