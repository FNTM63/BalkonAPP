import uuid
from io import BytesIO
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 МБ
MAX_DIMENSION = 1600
JPEG_QUALITY = 80


def process_uploaded_image(uploaded_file):
    if uploaded_file.size > MAX_IMAGE_SIZE:
        raise ValueError(f'Файл «{uploaded_file.name}» превышает лимит 10 МБ.')

    try:
        img = Image.open(uploaded_file)
        # Применяем ориентацию из EXIF до того, как метаданные будут удалены
        img = ImageOps.exif_transpose(img)
    except (UnidentifiedImageError, OSError):
        raise ValueError(f'Файл «{uploaded_file.name}» не является корректным изображением.')

    if img.mode in ('RGBA', 'P', 'LA'):
        background = Image.new('RGB', img.size, (255, 255, 255))
        if img.mode == 'P':
            img = img.convert('RGBA')
        background.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
        img = background
    elif img.mode != 'RGB':
        img = img.convert('RGB')

    img.thumbnail((MAX_DIMENSION, MAX_DIMENSION), Image.Resampling.LANCZOS)

    buffer = BytesIO()
    # Сохранение без параметра exif= гарантированно очищает все метаданные (GPS, камера и т.д.)
    img.save(buffer, format='JPEG', quality=JPEG_QUALITY, optimize=True)

    safe_name = f'{uuid.uuid4().hex}.jpg'
    return ContentFile(buffer.getvalue(), name=safe_name)