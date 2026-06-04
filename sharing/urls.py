from django.urls import path
from . import views

urlpatterns = [
    # Upload page — home
    path("", views.upload_page, name="upload"),

    # Retrieve page — enter code and download files
    path("retrieve/", views.retrieve_page, name="retrieve"),

    # Download a specific file by its DB id
    path("download/<int:file_item_id>/", views.download_file, name="download"),
]
