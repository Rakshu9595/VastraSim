import base64
import logging
from io import BytesIO
from typing import Union

from PIL import Image, ImageOps, UnidentifiedImageError


logger = logging.getLogger(__name__)


# --------------------------------------------------
# Configuration
# --------------------------------------------------

MAX_OUTPUT_WIDTH = 2048
MAX_OUTPUT_HEIGHT = 2048

MIN_OUTPUT_WIDTH = 100
MIN_OUTPUT_HEIGHT = 100

MAX_OUTPUT_PIXELS = (
    MAX_OUTPUT_WIDTH * MAX_OUTPUT_HEIGHT
)

JPEG_QUALITY = 92


# --------------------------------------------------
# Image validation
# --------------------------------------------------

def validate_generated_image(
    image: Image.Image
) -> None:
    """
    Validate the generated PIL image.
    """

    if not isinstance(image, Image.Image):
        raise TypeError(
            "Generated output must be a PIL Image."
        )

    width, height = image.size

    if width <= 0 or height <= 0:
        raise ValueError(
            "Generated image has invalid dimensions."
        )

    if (
        width < MIN_OUTPUT_WIDTH
        or height < MIN_OUTPUT_HEIGHT
    ):
        raise ValueError(
            "Generated image dimensions are too small."
        )

    if width * height > MAX_OUTPUT_PIXELS:
        logger.warning(
            "Generated image exceeds maximum pixel count."
        )


# --------------------------------------------------
# Normalize generated image
# --------------------------------------------------

def normalize_generated_image(
    image: Image.Image
) -> Image.Image:
    """
    Normalize the generated image for delivery.

    Returns:
        A normalized RGB PIL Image.
    """

    validate_generated_image(image)

    try:
        # Apply EXIF orientation if present.
        image = ImageOps.exif_transpose(image)

        # Convert to RGB.
        image = image.convert("RGB")

        # Resize only when the image exceeds
        # the configured maximum dimensions.
        image.thumbnail(
            (
                MAX_OUTPUT_WIDTH,
                MAX_OUTPUT_HEIGHT
            ),
            Image.Resampling.LANCZOS
        )

        if image.width < MIN_OUTPUT_WIDTH:
            raise ValueError(
                "Output image width is too small."
            )

        if image.height < MIN_OUTPUT_HEIGHT:
            raise ValueError(
                "Output image height is too small."
            )

        return image

    except Exception as error:
        logger.exception(
            "Failed to normalize generated image."
        )

        raise ValueError(
            "Generated image could not be normalized."
        ) from error


# --------------------------------------------------
# Convert image to JPEG bytes
# --------------------------------------------------

def image_to_jpeg_bytes(
    image: Image.Image,
    quality: int = JPEG_QUALITY
) -> bytes:
    """
    Convert a PIL image to optimized JPEG bytes.
    """

    if not 1 <= quality <= 100:
        raise ValueError(
            "JPEG quality must be between 1 and 100."
        )

    normalized_image = normalize_generated_image(
        image
    )

    output_buffer = BytesIO()

    normalized_image.save(
        output_buffer,
        format="JPEG",
        quality=quality,
        optimize=True,
        progressive=True
    )

    image_bytes = output_buffer.getvalue()

    if not image_bytes:
        raise RuntimeError(
            "Failed to encode generated image."
        )

    logger.info(
        "Generated image encoded: %s x %s, %s bytes",
        normalized_image.width,
        normalized_image.height,
        len(image_bytes)
    )

    return image_bytes


# --------------------------------------------------
# Encode image as Base64
# --------------------------------------------------

def image_to_base64(
    image: Image.Image,
    quality: int = JPEG_QUALITY
) -> str:
    """
    Convert a generated PIL image to Base64 JPEG.
    """

    image_bytes = image_to_jpeg_bytes(
        image,
        quality=quality
    )

    return base64.b64encode(
        image_bytes
    ).decode("utf-8")


# --------------------------------------------------
# Decode Base64 image
# --------------------------------------------------

def base64_to_image(
    image_base64: str
) -> Image.Image:
    """
    Decode Base64 image data into a PIL RGB image.

    Use only for trusted internal AI-service data.
    """

    if not isinstance(image_base64, str):
        raise TypeError(
            "Base64 image data must be a string."
        )

    if not image_base64.strip():
        raise ValueError(
            "Base64 image data cannot be empty."
        )

    try:
        image_bytes = base64.b64decode(
            image_base64,
            validate=True
        )

        with Image.open(
            BytesIO(image_bytes)
        ) as image:

            image.load()

            return normalize_generated_image(
                image.copy()
            )

    except (
        ValueError,
        UnidentifiedImageError
    ) as error:
        logger.exception(
            "Invalid Base64 image data."
        )

        raise ValueError(
            "Unable to decode Base64 image."
        ) from error


# --------------------------------------------------
# Get image information
# --------------------------------------------------

def get_image_info(
    image: Image.Image
) -> dict:
    """
    Return basic generated image information.
    """

    validate_generated_image(image)

    return {
        "format": image.format or "unknown",
        "width": image.width,
        "height": image.height,
        "mode": image.mode
    }


# --------------------------------------------------
# Main postprocessing function
# --------------------------------------------------

def postprocess_generated_image(
    image: Image.Image
) -> Image.Image:
    """
    Main postprocessing entry point.

    Returns a normalized RGB PIL image.
    """

    logger.info(
        "Starting generated image postprocessing."
    )

    processed_image = normalize_generated_image(
        image
    )

    logger.info(
        "Image postprocessing completed."
    )

    return processed_image