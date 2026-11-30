import logging
from io import BytesIO
from typing import Tuple

from PIL import (
    Image,
    ImageOps,
    UnidentifiedImageError
)


logger = logging.getLogger(__name__)


# --------------------------------------------------
# Configuration
# --------------------------------------------------

SUPPORTED_FORMATS = {
    "JPEG",
    "PNG",
    "WEBP"
}

MAX_IMAGE_WIDTH = 4096
MAX_IMAGE_HEIGHT = 4096

MIN_IMAGE_WIDTH = 100
MIN_IMAGE_HEIGHT = 100

MAX_IMAGE_PIXELS = (
    MAX_IMAGE_WIDTH * MAX_IMAGE_HEIGHT
)

# Neutral background for transparent clothing images.
TRANSPARENT_BACKGROUND = (255, 255, 255)


# --------------------------------------------------
# Validate image
# --------------------------------------------------

def validate_image(
    image: Image.Image,
    image_name: str = "Image"
) -> None:
    """
    Validate image format and dimensions.
    """

    if not isinstance(image, Image.Image):
        raise TypeError(
            f"{image_name} must be a PIL Image."
        )

    width, height = image.size

    if width <= 0 or height <= 0:
        raise ValueError(
            f"{image_name} has invalid dimensions."
        )

    if (
        width < MIN_IMAGE_WIDTH
        or height < MIN_IMAGE_HEIGHT
    ):
        raise ValueError(
            f"{image_name} is too small. "
            f"Minimum dimensions: "
            f"{MIN_IMAGE_WIDTH}x{MIN_IMAGE_HEIGHT}."
        )

    if (
        width > MAX_IMAGE_WIDTH
        or height > MAX_IMAGE_HEIGHT
        or width * height > MAX_IMAGE_PIXELS
    ):
        raise ValueError(
            f"{image_name} exceeds the maximum "
            f"allowed dimensions."
        )

    if image.format and image.format.upper() not in SUPPORTED_FORMATS:
        raise ValueError(
            f"Unsupported image format: {image.format}"
        )


# --------------------------------------------------
# Load image from bytes
# --------------------------------------------------

def load_image_from_bytes(
    image_bytes: bytes,
    image_name: str = "Image"
) -> Image.Image:
    """
    Safely load an image from binary data.

    The compressed input is checked before decoding.
    Pillow's decompression-bomb protection is also enabled.
    """

    if not isinstance(image_bytes, bytes) or not image_bytes:
        raise ValueError(
            f"{image_name} data is empty or invalid."
        )

    try:
        # First inspect the image without fully decoding it.
        with Image.open(BytesIO(image_bytes)) as image:
            if image.format not in SUPPORTED_FORMATS:
                raise ValueError(
                    f"Unsupported {image_name} format."
                )

            width, height = image.size

            if (
                width < MIN_IMAGE_WIDTH
                or height < MIN_IMAGE_HEIGHT
                or width > MAX_IMAGE_WIDTH
                or height > MAX_IMAGE_HEIGHT
                or width * height > MAX_IMAGE_PIXELS
            ):
                raise ValueError(
                    f"{image_name} dimensions are not supported."
                )

            # Reject animated images.
            if getattr(image, "is_animated", False):
                raise ValueError(
                    f"Animated {image_name} files are not supported."
                )

            image.verify()

        # Reopen after verify(), which invalidates the image object.
        with Image.open(BytesIO(image_bytes)) as image:
            image.load()
            return image.copy()

    except (
        UnidentifiedImageError,
        OSError
    ) as error:
        logger.exception(
            "Unable to decode %s.",
            image_name
        )

        raise ValueError(
            f"{image_name} is corrupted or invalid."
        ) from error


# --------------------------------------------------
# Correct image orientation
# --------------------------------------------------

def correct_image_orientation(
    image: Image.Image
) -> Image.Image:
    """
    Apply EXIF orientation correction.
    """

    return ImageOps.exif_transpose(image)


# --------------------------------------------------
# Handle transparency
# --------------------------------------------------

def remove_transparency(
    image: Image.Image,
    background: Tuple[int, int, int] = TRANSPARENT_BACKGROUND
) -> Image.Image:
    """
    Composite transparent images onto a solid background.

    This avoids unexpected transparency issues during inference.
    """

    if image.mode in ("RGBA", "LA") or "transparency" in image.info:

        rgba_image = image.convert("RGBA")

        background_image = Image.new(
            "RGBA",
            rgba_image.size,
            background + (255,)
        )

        result = Image.alpha_composite(
            background_image,
            rgba_image
        )

        return result.convert("RGB")

    return image.convert("RGB")


# --------------------------------------------------
# Resize large images
# --------------------------------------------------

def resize_image(
    image: Image.Image,
    max_width: int = MAX_IMAGE_WIDTH,
    max_height: int = MAX_IMAGE_HEIGHT
) -> Image.Image:
    """
    Resize an image while preserving its aspect ratio.

    Smaller images are not enlarged.
    """

    if max_width <= 0 or max_height <= 0:
        raise ValueError(
            "Resize dimensions must be positive."
        )

    image = image.copy()

    image.thumbnail(
        (max_width, max_height),
        Image.Resampling.LANCZOS
    )

    return image


# --------------------------------------------------
# Convert image to RGB
# --------------------------------------------------

def convert_to_rgb(
    image: Image.Image
) -> Image.Image:
    """
    Convert an image into RGB format.
    """

    if image.mode == "RGB":
        return image

    return remove_transparency(image)


# --------------------------------------------------
# General image preprocessing
# --------------------------------------------------

def preprocess_image(
    image: Image.Image,
    image_name: str = "Image"
) -> Image.Image:
    """
    Apply common preprocessing to an input image.

    Returns:
        A validated RGB PIL image.
    """

    logger.info(
        "Preprocessing %s.",
        image_name
    )

    validate_image(
        image,
        image_name
    )

    # Correct orientation.
    image = correct_image_orientation(image)

    # Convert to RGB and handle transparency.
    image = convert_to_rgb(image)

    # Resize if necessary.
    image = resize_image(image)

    # Final validation.
    if image.mode != "RGB":
        raise ValueError(
            f"{image_name} could not be converted to RGB."
        )

    logger.info(
        "%s preprocessing completed: %s x %s",
        image_name,
        image.width,
        image.height
    )

    return image


# --------------------------------------------------
# Person image preprocessing
# --------------------------------------------------

def preprocess_person_image(
    image: Image.Image
) -> Image.Image:
    """
    Prepare the user's photograph for virtual try-on.

    The image is not cropped automatically because
    removing the head, legs, or body can affect results.
    """

    logger.info(
        "Preparing person image."
    )

    processed_image = preprocess_image(
        image,
        image_name="Person image"
    )

    return processed_image


# --------------------------------------------------
# Garment image preprocessing
# --------------------------------------------------

def preprocess_garment_image(
    image: Image.Image
) -> Image.Image:
    """
    Prepare the clothing product image for virtual try-on.

    Preserves the complete garment and its aspect ratio.
    """

    logger.info(
        "Preparing garment image."
    )

    processed_image = preprocess_image(
        image,
        image_name="Garment image"
    )

    return processed_image


# --------------------------------------------------
# Preprocess both images
# --------------------------------------------------

def preprocess_tryon_images(
    person_image: Image.Image,
    garment_image: Image.Image
) -> Tuple[Image.Image, Image.Image]:
    """
    Prepare both input images for FASHN VTON.

    Returns:
        person_image, garment_image
    """

    processed_person = preprocess_person_image(
        person_image
    )

    processed_garment = preprocess_garment_image(
        garment_image
    )

    return (
        processed_person,
        processed_garment
    )


# --------------------------------------------------
# Image information
# --------------------------------------------------

def get_image_dimensions(
    image: Image.Image
) -> dict:
    """
    Return image metadata for logging and debugging.
    """

    return {
        "width": image.width,
        "height": image.height,
        "mode": image.mode,
        "format": image.format or "unknown"
    }