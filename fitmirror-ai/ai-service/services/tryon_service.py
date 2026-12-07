import asyncio
import ipaddress
import logging
import os
import socket
from urllib.parse import urlparse

import httpx

from PIL import Image

from services.image_preprocessing import (
    load_image_from_bytes,
    preprocess_tryon_images
)

from services.image_postprocessing import (
    postprocess_generated_image
)

from model.inference import run_inference


logger = logging.getLogger(__name__)


# --------------------------------------------------
# Configuration
# --------------------------------------------------

IMAGE_DOWNLOAD_TIMEOUT = float(
    os.getenv("IMAGE_DOWNLOAD_TIMEOUT", "20")
)

MAX_IMAGE_SIZE = int(
    os.getenv("MAX_INPUT_IMAGE_SIZE", str(10 * 1024 * 1024))
)

MAX_CONCURRENT_DOWNLOADS = int(
    os.getenv("MAX_CONCURRENT_DOWNLOADS", "4")
)

ALLOWED_IMAGE_HOSTS = [
    host.strip().lower()
    for host in os.getenv(
        "ALLOWED_IMAGE_HOSTS", ""
    ).split(",")
    if host.strip()
]

DOWNLOAD_SEMAPHORE = asyncio.Semaphore(
    MAX_CONCURRENT_DOWNLOADS
)


# --------------------------------------------------
# URL validation
# --------------------------------------------------

def validate_image_url(image_url: str) -> str:
    """
    Validate the syntax and basic security of an image URL.

    Only HTTPS URLs on standard port 443 are accepted.
    """

    if not isinstance(image_url, str) or not image_url.strip():
        raise ValueError("Image URL is required.")

    try:
        parsed = urlparse(image_url.strip())

        if parsed.scheme.lower() != "https":
            raise ValueError("Only HTTPS image URLs are allowed.")

        if not parsed.hostname:
            raise ValueError("Image URL must contain a hostname.")

        if parsed.username or parsed.password:
            raise ValueError("Image URLs cannot contain credentials.")

        if parsed.port not in (None, 443):
            raise ValueError("Non-standard image URL ports are not allowed.")

        hostname = parsed.hostname.lower().rstrip(".")

        if hostname == "localhost" or hostname.endswith(".localhost"):
            raise ValueError("Localhost image URLs are not allowed.")

        if ALLOWED_IMAGE_HOSTS:
            allowed = any(
                hostname == domain or hostname.endswith("." + domain)
                for domain in ALLOWED_IMAGE_HOSTS
            )

            if not allowed:
                raise ValueError("Image host is not allowlisted.")

        return hostname

    except ValueError:
        raise

    except Exception as error:
        raise ValueError("Invalid image URL.") from error


# --------------------------------------------------
# DNS and IP validation
# --------------------------------------------------

async def validate_public_host(hostname: str) -> None:
    """
    Resolve a hostname and reject non-public IP addresses.

    Important:
    This is a preliminary check, not complete SSRF protection.
    Production deployments must also pin the connection to
    validated IP addresses or enforce outbound network rules.
    """

    loop = asyncio.get_running_loop()

    try:
        records = await loop.getaddrinfo(
            hostname,
            443,
            type=socket.SOCK_STREAM
        )

    except socket.gaierror as error:
        raise ValueError(
            "Unable to resolve image host."
        ) from error

    if not records:
        raise ValueError("Image host has no DNS records.")

    addresses = {
        record[4][0]
        for record in records
    }

    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)

            if not ip.is_global:
                raise ValueError(
                    "Image host resolves to a non-public IP address."
                )

        except ValueError as error:
            if "non-public" in str(error):
                raise

            raise ValueError(
                "Image host has an invalid IP address."
            ) from error


# --------------------------------------------------
# Download remote image
# --------------------------------------------------

async def download_image(
    image_url: str,
    image_name: str = "Image"
) -> bytes:
    """
    Download an image with timeout and size restrictions.

    Redirects are disabled to prevent an unvalidated
    redirect from accessing another host.
    """

    hostname = validate_image_url(image_url)

    await validate_public_host(hostname)

    timeout = httpx.Timeout(
        IMAGE_DOWNLOAD_TIMEOUT,
        connect=10.0
    )

    headers = {
        "Accept": "image/jpeg,image/png,image/webp",
        "User-Agent": "FitMirrorAI/1.0"
    }

    async with DOWNLOAD_SEMAPHORE:

        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                follow_redirects=False,
                trust_env=False
            ) as client:

                async with client.stream(
                    "GET",
                    image_url,
                    headers=headers
                ) as response:

                    if response.status_code in (301, 302, 303, 307, 308):
                        raise ValueError(
                            f"{image_name} URL redirects are not allowed."
                        )

                    response.raise_for_status()

                    content_type = response.headers.get(
                        "content-type", ""
                    ).split(";")[0].strip().lower()

                    allowed_content_types = {
                        "image/jpeg",
                        "image/png",
                        "image/webp"
                    }

                    if content_type not in allowed_content_types:
                        raise ValueError(
                            f"{image_name} has an unsupported content type."
                        )

                    content_length = response.headers.get(
                        "content-length"
                    )

                    if content_length:
                        try:
                            if int(content_length) > MAX_IMAGE_SIZE:
                                raise ValueError(
                                    f"{image_name} exceeds the maximum size."
                                )
                        except ValueError as error:
                            if "maximum size" in str(error):
                                raise

                            raise ValueError(
                                "Invalid image content length."
                            ) from error

                    image_data = bytearray()

                    async for chunk in response.aiter_bytes():
                        image_data.extend(chunk)

                        if len(image_data) > MAX_IMAGE_SIZE:
                            raise ValueError(
                                f"{image_name} exceeds the maximum "
                                "allowed download size."
                            )

                    if not image_data:
                        raise ValueError(
                            f"{image_name} download is empty."
                        )

                    logger.info(
                        "%s downloaded successfully (%s bytes).",
                        image_name,
                        len(image_data)
                    )

                    return bytes(image_data)

        except httpx.TimeoutException as error:
            logger.warning(
                "%s download timed out.",
                image_name
            )

            raise RuntimeError(
                f"{image_name} download timed out."
            ) from error

        except httpx.HTTPStatusError as error:
            logger.warning(
                "%s download returned HTTP %s.",
                image_name,
                error.response.status_code
            )

            raise RuntimeError(
                f"Unable to download {image_name}."
            ) from error

        except httpx.RequestError as error:
            logger.exception(
                "%s download failed.",
                image_name
            )

            raise RuntimeError(
                f"Unable to connect to {image_name} host."
            ) from error


# --------------------------------------------------
# Load and validate images
# --------------------------------------------------

async def load_input_images(
    person_image_url: str,
    garment_image_url: str
):
    """
    Download and decode person and garment images.
    """

    person_bytes, garment_bytes = await asyncio.gather(
        download_image(
            person_image_url,
            "Person image"
        ),
        download_image(
            garment_image_url,
            "Garment image"
        )
    )

    person_image = load_image_from_bytes(
        person_bytes,
        "Person image"
    )

    garment_image = load_image_from_bytes(
        garment_bytes,
        "Garment image"
    )

    return person_image, garment_image


# --------------------------------------------------
# Preprocess images
# --------------------------------------------------

def preprocess_images(
    person_image: Image.Image,
    garment_image: Image.Image
):
    """
    Prepare both images for FASHN inference.
    """

    return preprocess_tryon_images(
        person_image,
        garment_image
    )


# --------------------------------------------------
# Run model inference
# --------------------------------------------------

async def execute_inference(
    person_image: Image.Image,
    garment_image: Image.Image,
    category: str
) -> Image.Image:
    """
    Execute blocking model inference in a worker thread.

    This avoids blocking the FastAPI event loop.
    """

    return await asyncio.to_thread(
        run_inference,
        person_image,
        garment_image,
        category
    )


# --------------------------------------------------
# Main virtual try-on workflow
# --------------------------------------------------

async def generate_tryon_from_urls(
    person_image_url: str,
    garment_image_url: str,
    category: str
) -> Image.Image:
    """
    Complete virtual try-on workflow.

    Args:
        person_image_url:
            Secure URL of the user's photograph.

        garment_image_url:
            Secure URL of the clothing image.

        category:
            tops, bottoms, or one-pieces.

    Returns:
        Final processed PIL image.
    """

    logger.info(
        "Starting virtual try-on workflow. Category: %s",
        category
    )

    try:
        # Step 1: Download and load input images.
        person_image, garment_image = await load_input_images(
            person_image_url,
            garment_image_url
        )

        # Step 2: Preprocess both images.
        person_image, garment_image = preprocess_images(
            person_image,
            garment_image
        )

        # Step 3: Run FASHN VTON inference.
        generated_image = await execute_inference(
            person_image=person_image,
            garment_image=garment_image,
            category=category
        )

        # Step 4: Postprocess generated output.
        final_image = postprocess_generated_image(
            generated_image
        )

        logger.info(
            "Virtual try-on workflow completed successfully."
        )

        return final_image

    except Exception:
        logger.exception(
            "Virtual try-on workflow failed."
        )

        raise
