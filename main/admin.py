# app/admin.py
import base64
from io import BytesIO

import qrcode
from django.contrib import admin, messages
from django import forms
from django.utils.html import format_html
from django.contrib.admin.helpers import ActionForm
from django import forms

from django.utils.safestring import mark_safe

from .models import Gallery, MediaItem, VisitLog, GalleryComment


class MediaItemInline(admin.TabularInline):
    model = MediaItem
    extra = 0
    fields = ("file", "preview", "kind", "caption", "sort_order", "is_featured")
    readonly_fields = ("preview",)

    @admin.display(description="Preview")
    def preview(self, obj: MediaItem):
        if not obj or not obj.file:
            return "-"
        # Простое превью для изображений
        if (obj.mime_type or "").startswith("image/"):
            return format_html('<img src="{}" style="max-height:120px;"/>', obj.file.url)
        # Заглушка для видео
        if (obj.mime_type or "").startswith("video/"):
            return mark_safe("🎬 Video")
        return "—"


class GalleryCommentInline(admin.TabularInline):
    model = GalleryComment
    extra = 0
    fields = ("media", "author", "text", "created_at")
    readonly_fields = ("created_at",)


# (Удалено) Генерация отдельных QRTag — больше не требуется


# ---------- Gallery Admin ----------

@admin.register(Gallery)
class GalleryAdmin(admin.ModelAdmin):
    list_display = (
        "uuid",
        "title",
        "template_key",
        "media_count",
        "qr_preview_small",
        "is_active",
        "created_at",
        "public_path",
    )
    list_filter = ("is_active", "created_at", "updated_at")
    search_fields = ("uuid", "title", "template_key")
    readonly_fields = ("uuid", "first_opened_at", "created_at", "updated_at", "public_path_help", "qr_preview_big", "qr_download_help")
    inlines = (MediaItemInline, GalleryCommentInline)

    # Экшены для QR не нужны, QR генерируется по uuid галереи

    fieldsets = (
        ("Основное", {
            "fields": ("uuid", "title", "template_key", "is_active"),
        }),
        ("Доступ и защита (необязательно)", {
            "fields": ("view_pin", "upload_pin"),
            "classes": ("collapse",)
        }),
        ("Служебное", {
            "fields": ("first_opened_at", "public_path_help", "qr_preview_big", "qr_download_help", "created_at", "updated_at"),
        }),
    )

    @admin.display(description="Публичный путь")
    def public_path(self, obj: Gallery):
        # Можно заменить на reverse(...) если настроено именованное URL
        return f"/g/{obj.public_url_slug}"

    @admin.display(description="Справка по публичной ссылке")
    def public_path_help(self, obj: Gallery):
        return mark_safe(
            f'Публичный URL (пример): <code>/g/{obj.public_url_slug}</code><br>'
            "Подставьте домен вашего проекта."
        )

    @admin.display(description="Медиа", ordering="id")
    def media_count(self, obj: Gallery):
        return obj.media.count()

    @admin.display(description="QR")
    def qr_preview_small(self, obj: Gallery):
        url = f"/g/{obj.public_url_slug}"
        img = qrcode.make(url)
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        img_str = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return format_html(
            '<img src="data:image/png;base64,{}" width="70" height="70"/>',
            img_str
        )

    @admin.display(description="QR-код (крупно)")
    def qr_preview_big(self, obj: Gallery):
        url = f"/g/{obj.public_url_slug}"
        img = qrcode.make(url)
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        img_str = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return format_html(
            '<img src="data:image/png;base64,{}" width="180" height="180"/>',
            img_str
        )

    @admin.display(description="Скачать QR")
    def qr_download_help(self, obj: Gallery):
        return mark_safe(
            f'<a href="/qr/{obj.public_url_slug}/download/" target="_blank">Скачать PNG</a>'
        )


## Раздел для QRTag удалён — теперь QR встроен в Gallery


# ---------- MediaItem Admin ----------

@admin.register(MediaItem)
class MediaItemAdmin(admin.ModelAdmin):
    list_display = ("id", "gallery", "kind", "caption", "is_featured", "sort_order", "file_size_fmt", "uploaded_at")
    list_filter = ("kind", "is_featured", "uploaded_at")
    search_fields = ("caption", "gallery__uuid", "gallery__title", "mime_type")
    readonly_fields = ("mime_type", "file_size", "uploaded_at", "preview")
    fields = ("gallery", "file", "preview", "kind", "caption", "sort_order", "is_featured", "mime_type", "file_size", "uploaded_at")

    @admin.display(description="Preview")
    def preview(self, obj: MediaItem):
        if not obj or not obj.file:
            return "-"
        if (obj.mime_type or "").startswith("image/"):
            return format_html('<img src="{}" style="max-height:200px;"/>', obj.file.url)
        if (obj.mime_type or "").startswith("video/"):
            return mark_safe("🎬 Video")
        return "—"

    @admin.display(description="Размер")
    def file_size_fmt(self, obj: MediaItem):
        s = int(obj.file_size or 0)
        if s >= 1024**2:
            return f"{s/1024**2:.1f} MB"
        if s >= 1024:
            return f"{s/1024:.1f} KB"
        return f"{s} B"


# ---------- VisitLog Admin (опционально) ----------

@admin.register(VisitLog)
class VisitLogAdmin(admin.ModelAdmin):
    list_display = ("gallery", "occurred_at", "ip", "ua_short")
    list_filter = ("occurred_at",)
    search_fields = ("gallery__uuid", "ip", "user_agent")

    @admin.display(description="UA")
    def ua_short(self, obj: VisitLog):
        if not obj.user_agent:
            return "-"
        return (obj.user_agent[:80] + "…") if len(obj.user_agent) > 80 else obj.user_agent


@admin.register(GalleryComment)
class GalleryCommentAdmin(admin.ModelAdmin):
    list_display = ("gallery", "media", "author", "short_text", "created_at")
    list_filter = ("created_at",)
    search_fields = ("author", "text", "gallery__uuid", "gallery__title")

    @admin.display(description="Сообщение")
    def short_text(self, obj: GalleryComment):
        return (obj.text[:80] + "…") if len(obj.text) > 80 else obj.text
