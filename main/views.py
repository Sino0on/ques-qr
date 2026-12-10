# app/views.py
from io import BytesIO
import qrcode
from django.http import HttpResponse, Http404
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.utils import timezone
from django.conf import settings

from .models import Gallery, MediaItem, GalleryComment
from .forms import MultiUploadForm, CommentForm

# Лимиты по типам медиа для отдельных шаблонов (остальные — просто максимум 5 медиа)
TYPE_LIMITS = {
    "year_farewell": {"image": 4, "video": 1},
}
TYPE_LABELS = {"image": "фото", "video": "видео"}

# уже были:
def qrcode_image(request, uuid: str):
    gallery = get_object_or_404(Gallery, uuid=uuid)
    url = request.build_absolute_uri(f"/g/{gallery.public_url_slug}")
    img = qrcode.make(url)
    resp = HttpResponse(content_type="image/png")
    img.save(resp, "PNG")
    return resp

def qrcode_download(request, uuid: str):
    gallery = get_object_or_404(Gallery, uuid=uuid)
    url = request.build_absolute_uri(f"/g/{gallery.public_url_slug}")
    img = qrcode.make(url)
    buf = BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    resp = HttpResponse(buf.getvalue(), content_type="image/png")
    resp["Content-Disposition"] = f'attachment; filename="qrcode_{gallery.uuid}.png"'
    return resp


# новая вьюха галереи с загрузкой
def gallery_view(request, uuid: str):
    gallery = get_object_or_404(Gallery.objects.prefetch_related("media"), uuid=uuid)

    # первое открытие зафиксируем один раз
    if not gallery.first_opened_at:
        gallery.first_opened_at = timezone.now()
        gallery.save(update_fields=["first_opened_at"])

    # лимиты (можно вынести в settings)
    max_mb = getattr(settings, "GALLERY_MAX_UPLOAD_MB", 100)
    max_bytes = max_mb * 1024 * 1024
    allowed_prefixes = ("image/", "video/")  # разрешаем картинки и видео

    if request.method == "POST":
        form = MultiUploadForm(request.POST)
        if form.is_valid():
            want_pin = gallery.upload_pin.strip() if gallery.upload_pin else ""
            got_pin = form.cleaned_data.get("pin", "").strip()
            if want_pin and want_pin != got_pin:
                messages.error(request, "Неверный PIN для загрузки.")
                return redirect("gallery_view", uuid=str(gallery.uuid))

            files = request.FILES.getlist("files")  # <-- берём напрямую
            caption = form.cleaned_data.get("caption", "").strip()
            start_order = form.cleaned_data.get("sort_order")

            if not files:
                messages.error(request, "Не выбраны файлы.")
                return redirect("gallery_view", uuid=str(gallery.uuid))


            # лимит максимум 5 медиа в галерее
            existing = gallery.media.count()
            remaining = max(0, 5 - existing)
            if remaining <= 0:
                messages.error(request, "Достигнут лимит: максимум 5 медиа в этой галерее.")
                return redirect("gallery_view", uuid=str(gallery.uuid))

            # будем загружать не больше remaining
            # (для шаблонов с лимитами по типам отбор делаем ниже, чтобы видео не отрезалось)
            type_limits = TYPE_LIMITS.get(gallery.template_key)
            if not type_limits:
                files = files[:remaining]

            created = 0
            errors = 0
            type_counts = {
                "image": gallery.media.filter(kind=MediaItem.MediaKind.IMAGE).count(),
                "video": gallery.media.filter(kind=MediaItem.MediaKind.VIDEO).count(),
            }
            # базовый порядок: если указан, используем его, иначе продолжаем от текущего
            base_order = start_order if isinstance(start_order, int) else existing
            for idx, f in enumerate(files):
                # валидации
                size_ok = (f.size or 0) <= max_bytes
                mime = getattr(f, "content_type", "") or ""
                type_ok = mime.startswith(allowed_prefixes)

                if not size_ok:
                    messages.warning(request, f"{f.name}: превышает {max_mb} MB.")
                    errors += 1
                    continue
                if not type_ok:
                    messages.warning(request, f"{f.name}: недопустимый тип ({mime}).")
                    errors += 1
                    continue
                if type_limits:
                    kind = "image" if mime.startswith("image/") else "video"
                    if type_counts[kind] >= type_limits[kind]:
                        messages.warning(
                            request,
                            f"{f.name}: в этой галерее можно не больше "
                            f"{type_limits['image']} фото и {type_limits['video']} видео.",
                        )
                        errors += 1
                        continue
                    type_counts[kind] += 1

                MediaItem.objects.create(
                    gallery=gallery,
                    file=f,
                    caption=caption,
                    sort_order=base_order + idx,
                    # kind/mime/file_size автоопределятся в save()
                )
                created += 1

            if created:
                messages.success(request, f"Загружено файлов: {created}.")
                if not type_limits and len(request.FILES.getlist("files")) > remaining:
                    messages.warning(request, "Часть файлов не загружена: достигнут лимит 5 медиа.")
            if errors and not created:
                messages.error(request, "Ни один файл не был загружен.")
            return redirect("gallery_view", uuid=str(gallery.uuid))
        else:
            print(form.errors)
    else:
        form = MultiUploadForm()

    context = {
        "gallery": gallery,
        "media_items": gallery.media.prefetch_related("comments").order_by("sort_order", "uploaded_at"),
        "form": form,
        "max_mb": max_mb,
        "need_pin": bool(gallery.upload_pin.strip()) if gallery.upload_pin else False,
        "comments": gallery.comments.filter(media__isnull=True),
        "type_limits": TYPE_LIMITS.get(gallery.template_key),
    }
    # рендерим шаблон по ключу (default/valentine/…)
    return render(request, f"galleries/{gallery.template_key}.html", context)


def media_delete(request, uuid: str, item_id: int):
    if request.method != "POST":
        raise Http404()

    gallery = get_object_or_404(Gallery, uuid=uuid)
    item = get_object_or_404(MediaItem, id=item_id, gallery=gallery)

    # удалить файл из стораджа и запись
    try:
        if item.file:
            item.file.delete(save=False)
    except Exception:
        pass
    item.delete()
    messages.success(request, "Медиа удалено.")
    return redirect("gallery_view", uuid=str(gallery.uuid))


def comment_add(request, uuid: str):
    if request.method != "POST":
        raise Http404()

    gallery = get_object_or_404(Gallery, uuid=uuid)
    form = CommentForm(request.POST)

    # комментарий может относиться к конкретному фото/видео
    media = None
    media_id = request.POST.get("media_id", "").strip()
    if media_id.isdigit():
        media = MediaItem.objects.filter(id=int(media_id), gallery=gallery).first()
    anchor = f"m-{media.id}" if media else "comments"

    if form.is_valid() and form.cleaned_data["text"].strip():
        GalleryComment.objects.create(
            gallery=gallery,
            media=media,
            author=form.cleaned_data.get("author", "").strip(),
            text=form.cleaned_data["text"].strip(),
        )
        messages.success(request, "Спасибо! Ваше сообщение сохранено.")
    else:
        messages.error(request, "Напишите сообщение (до 1000 символов).")
    return redirect(f"/g/{gallery.uuid}/#{anchor}")
