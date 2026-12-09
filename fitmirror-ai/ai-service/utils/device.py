import logging
import os

import torch


logger = logging.getLogger(__name__)


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

# Supported values: auto, cuda, cpu
DEVICE_SETTING = os.getenv("VTON_DEVICE", "auto").strip().lower()


# --------------------------------------------------
# DEVICE VALIDATION
# --------------------------------------------------

def is_cuda_available() -> bool:
    """
    Check whether CUDA is available.

    Returns:
        bool: True if CUDA is available.
    """
    try:
        return torch.cuda.is_available()

    except Exception as error:
        logger.warning("CUDA availability check failed: %s", error)
        return False


def get_cuda_device_count() -> int:
    """
    Return the number of available CUDA devices.
    """
    if not is_cuda_available():
        return 0

    try:
        return torch.cuda.device_count()

    except Exception as error:
        logger.warning("Unable to detect CUDA devices: %s", error)
        return 0


# --------------------------------------------------
# DEVICE SELECTION
# --------------------------------------------------

def get_device() -> torch.device:
    """
    Select the appropriate PyTorch device.

    VTON_DEVICE=auto:
        Automatically selects CUDA or CPU.

    VTON_DEVICE=cuda:
        Requires CUDA availability.

    VTON_DEVICE=cpu:
        Forces CPU execution.

    Returns:
        torch.device
    """

    if DEVICE_SETTING not in {"auto", "cuda", "cpu"}:
        raise ValueError(
            "Invalid VTON_DEVICE setting. "
            "Use 'auto', 'cuda', or 'cpu'."
        )

    if DEVICE_SETTING == "cpu":
        logger.info("Using CPU for model inference.")
        return torch.device("cpu")

    if DEVICE_SETTING == "cuda":
        if not is_cuda_available():
            raise RuntimeError(
                "CUDA was requested, but CUDA is unavailable. "
                "Check your NVIDIA GPU, driver, and PyTorch installation."
            )

        logger.info("Using CUDA for model inference.")
        return torch.device("cuda")

    # Automatic device selection
    if is_cuda_available():
        logger.info("CUDA detected. Using GPU for model inference.")
        return torch.device("cuda")

    logger.warning(
        "CUDA is unavailable. Falling back to CPU."
    )

    return torch.device("cpu")


# --------------------------------------------------
# DEVICE INFORMATION
# --------------------------------------------------

def get_device_info() -> dict:
    """
    Return information about the selected device.
    """

    device = get_device()

    information = {
        "device": str(device),
        "device_type": device.type,
        "cuda_available": is_cuda_available(),
        "cuda_device_count": get_cuda_device_count(),
        "gpu_name": None,
        "gpu_memory_total_gb": None,
        "gpu_memory_allocated_gb": None,
    }

    if device.type == "cuda":
        try:
            gpu_index = device.index or 0

            properties = torch.cuda.get_device_properties(
                gpu_index
            )

            allocated_memory = torch.cuda.memory_allocated(
                gpu_index
            )

            information.update({
                "gpu_name": properties.name,
                "gpu_memory_total_gb": round(
                    properties.total_memory / (1024 ** 3), 2
                ),
                "gpu_memory_allocated_gb": round(
                    allocated_memory / (1024 ** 3), 2
                ),
            })

        except Exception as error:
            logger.warning(
                "Could not retrieve GPU information: %s",
                error
            )

    return information


# --------------------------------------------------
# DEVICE STATUS
# --------------------------------------------------

def is_gpu_available() -> bool:
    """
    Check whether GPU acceleration is available.
    """
    return is_cuda_available()


def clear_gpu_cache() -> None:
    """
    Release unused cached CUDA memory.
    """

    if not is_cuda_available():
        return

    try:
        torch.cuda.empty_cache()
        logger.info("Unused CUDA cache cleared.")

    except Exception as error:
        logger.warning(
            "Could not clear CUDA cache: %s",
            error
        )


# --------------------------------------------------
# STARTUP CHECK
# --------------------------------------------------

def initialize_device() -> torch.device:
    """
    Initialize and log the selected device.

    Call this during AI service startup.
    """

    device = get_device()

    logger.info("FitMirror AI device initialized: %s", device)

    if device.type == "cuda":
        logger.info(
            "GPU information: %s",
            get_device_info()
        )
    else:
        logger.warning(
            "Running on CPU. Virtual try-on inference may be slow."
        )

    return device
