"""Local grayscale operations. No geometry change and no writes to the original."""

from PIL import Image, ImageChops, ImageFilter

from service.blocks import ScanAdjustment


def has_ink(image: Image.Image) -> bool:
    low, high = image.getextrema()
    if not isinstance(low, int) or not isinstance(high, int):
        raise TypeError("invalid_file")
    # Only uniform paper is known blank. Shadows, faint marks and an uncertain
    # decoding must go through recognition or explicit review.
    return low < 235 or low != high


def speckled(image: Image.Image) -> bool:
    if min(image.size) < 64:
        return False
    # Compare three native-resolution patches with a median. A scaled preview
    # would average away single-pixel specks. Require distributed evidence so
    # thin strokes on a clean line are left alone.
    width, height = min(152, image.width // 3), min(128, image.height // 3)
    count = 0
    for i in range(3):
        left = (image.width - width) * i // 2
        top = (image.height - height) * i // 2
        sample = image.crop((left, top, left + width, top + height))
        median = sample.filter(ImageFilter.MedianFilter(3))
        changes = ImageChops.subtract(median, sample).histogram()
        if sum(changes[80:]) > max(5, width * height // 240):
            count += 1
    return count >= 2


def stretch(image: Image.Image, black: int, white: int) -> Image.Image:
    return image.point(
        [
            max(0, min(255, (level - black) * 255 // (white - black)))
            for level in range(256)
        ]
    )


def prepare(image: Image.Image) -> tuple[Image.Image, ScanAdjustment | None]:
    denoise = speckled(image)
    if denoise:
        image = image.filter(ImageFilter.MedianFilter(3))
    # Ignore isolated outliers when estimating the useful tonal range.
    histogram = image.histogram()
    trim = max(1, image.width * image.height // 1000)

    def cut(bins: list[int]) -> int:
        seen = 0
        for level, pixels in enumerate(bins):
            seen += pixels
            if seen >= trim:
                return level
        return 255

    black = cut(histogram)
    white = 255 - cut(histogram[::-1])
    if 5 <= white - black <= 96:
        image = stretch(image, black, white)
    elif denoise:
        black, white = 0, 255
    else:
        return image, None
    return image, ScanAdjustment(denoise=denoise, black=black, white=white)


def apply(image: Image.Image, adjustment: ScanAdjustment) -> Image.Image:
    if adjustment.denoise:
        image = image.filter(ImageFilter.MedianFilter(3))
    if (adjustment.black, adjustment.white) != (0, 255):
        image = stretch(image, adjustment.black, adjustment.white)
    return image
