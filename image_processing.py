"""Локальное улучшение изображений без попыток выдать утраченные данные за оригинал."""

from io import BytesIO

from PIL import Image, ImageFilter, ImageOps

try:
    import cv2
    import numpy as np
except (ImportError, OSError):
    cv2 = np = None

MODES = {
    "auto": "Автоматически",
    "sharp": "Резкость",
    "noise": "Удаление шума",
    "contrast": "Контраст",
    "upscale": "Увеличение",
}


def open_image(data: bytes, max_pixels: int) -> Image.Image:
    """Открывает изображение из памяти, проверяет формат и разрешение, учитывает ориентацию EXIF."""
    with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as source:
        if source.width * source.height > max_pixels:
            raise ValueError("Слишком большое разрешение изображения.")
        if getattr(source, "is_animated", False):
            raise ValueError("Анимированные изображения не поддерживаются.")
        return ImageOps.exif_transpose(source).convert("RGB")


def sharpen(image: Image.Image) -> Image.Image:
    """Повышает резкость с помощью фильтра нерезкой маски."""
    return image.filter(ImageFilter.UnsharpMask(radius=1.6, percent=125, threshold=4))


def denoise(image: Image.Image) -> Image.Image:
    """Снижает шум через OpenCV или медианный фильтр Pillow."""
    if cv2 is not None and np is not None:
        # Билатеральный фильтр сохраняет границы объектов лучше гауссова размытия.
        return Image.fromarray(cv2.bilateralFilter(np.asarray(image), 5, 28, 28))
    return image.filter(ImageFilter.MedianFilter(size=3))


def contrast(image: Image.Image) -> Image.Image:
    """Корректирует локальный контраст через OpenCV или общий контраст через Pillow."""
    if cv2 is not None and np is not None:
        lab = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2LAB)
        lab[:, :, 0] = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(8, 8)).apply(lab[:, :, 0])
        return Image.fromarray(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB))
    return ImageOps.autocontrast(image, cutoff=1)


def process(data: bytes, mode: str, max_pixels: int) -> BytesIO:
    """Применяет выбранный режим и возвращает готовое JPEG-изображение в памяти."""
    image = open_image(data, max_pixels)
    if mode == "auto":
        result = sharpen(contrast(image))
    elif mode == "sharp":
        result = sharpen(image)
    elif mode == "noise":
        result = denoise(image)
    elif mode == "contrast":
        result = contrast(image)
    elif mode == "upscale":
        if image.width * image.height * 4 > max_pixels:
            raise ValueError("Для увеличения ×2 исходник слишком большой.")
        result = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
        result = sharpen(result)
    else:
        raise ValueError("Неизвестный режим обработки.")
    buffer = BytesIO()
    result.save(buffer, format="JPEG", quality=94, subsampling=0)
    buffer.seek(0)
    return buffer
