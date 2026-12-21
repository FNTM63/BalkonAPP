import uuid
from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 МБ
MAX_DIMENSION = 1600
JPEG_QUALITY = 80
ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
ALLOWED_FORMATS = {'JPEG', 'MPO', 'PNG', 'WEBP'}


def process_uploaded_image(uploaded_file):
    if uploaded_file.size > MAX_IMAGE_SIZE:
        raise ValueError(f'Файл «{uploaded_file.name}» превышает лимит 10 МБ.')

    ext = Path(uploaded_file.name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f'Файл «{uploaded_file.name}» имеет недопустимое расширение. '
            'Разрешены JPG, JPEG, PNG и WEBP.'
        )

    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as img:
            img_format = img.format
            img.verify()

        if img_format not in ALLOWED_FORMATS:
            raise ValueError(
                f'Файл «{uploaded_file.name}» не является поддерживаемым изображением '
                '(JPG, JPEG, PNG, WEBP).'
            )

        uploaded_file.seek(0)
        with Image.open(uploaded_file) as img:
            img = ImageOps.exif_transpose(img)

            if img.mode in ('RGBA', 'P', 'LA'):
                if img.mode == 'P':
                    img = img.convert('RGBA')
                background = Image.new('RGB', img.size, (255, 255, 255))
                background.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
                img = background
            elif img.mode != 'RGB':
                img = img.convert('RGB')

            img.thumbnail((MAX_DIMENSION, MAX_DIMENSION), Image.Resampling.LANCZOS)

            buffer = BytesIO()
            img.save(buffer, format='JPEG', quality=JPEG_QUALITY, optimize=True)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValueError(f'Файл «{uploaded_file.name}» повреждён или не является корректным изображением.')

    safe_name = f'{uuid.uuid4().hex}.jpg'
    return ContentFile(buffer.getvalue(), name=safe_name)   