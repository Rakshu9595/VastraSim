
import pytest
from PIL import Image
from unittest.mock import MagicMock, patch

from model.inference import run_inference


# --------------------------------------------------
# TEST HELPERS
# --------------------------------------------------

def create_test_image(
    color="white",
    size=(512, 512)
):
    """Create a simple PIL image for testing."""
    return Image.new("RGB", size, color)


# --------------------------------------------------
# TEST 1: VALID INFERENCE
# --------------------------------------------------

@patch("model.inference.get_pipeline")
def test_run_inference_success(mock_get_pipeline):
    """Inference should return an image for valid inputs."""

    expected_image = create_test_image("red")

    mock_pipeline = MagicMock()
    mock_pipeline.return_value.images = [expected_image]

    mock_get_pipeline.return_value = mock_pipeline

    person_image = create_test_image("blue")
    garment_image = create_test_image("green")

    result = run_inference(
        person_image=person_image,
        garment_image=garment_image,
        category="tops"
    )

    assert isinstance(result, Image.Image)
    assert result.size == expected_image.size

    mock_pipeline.assert_called_once()


# --------------------------------------------------
# TEST 2: INVALID PERSON IMAGE
# --------------------------------------------------

@patch("model.inference.get_pipeline")
def test_invalid_person_image(mock_get_pipeline):
    """Inference should reject an invalid person image."""

    garment_image = create_test_image()

    with pytest.raises((ValueError, TypeError)):
        run_inference(
            person_image=None,
            garment_image=garment_image,
            category="tops"
        )

    mock_get_pipeline.assert_not_called()


# --------------------------------------------------
# TEST 3: INVALID GARMENT IMAGE
# --------------------------------------------------

@patch("model.inference.get_pipeline")
def test_invalid_garment_image(mock_get_pipeline):
    """Inference should reject an invalid garment image."""

    person_image = create_test_image()

    with pytest.raises((ValueError, TypeError)):
        run_inference(
            person_image=person_image,
            garment_image=None,
            category="tops"
        )

    mock_get_pipeline.assert_not_called()


# --------------------------------------------------
# TEST 4: INVALID CATEGORY
# --------------------------------------------------

@patch("model.inference.get_pipeline")
def test_invalid_category(mock_get_pipeline):
    """Inference should reject unsupported categories."""

    person_image = create_test_image()
    garment_image = create_test_image()

    with pytest.raises(ValueError):
        run_inference(
            person_image=person_image,
            garment_image=garment_image,
            category="shoes"
        )

    mock_get_pipeline.assert_not_called()


# --------------------------------------------------
# TEST 5: SUPPORTED CATEGORIES
# --------------------------------------------------

@pytest.mark.parametrize(
    "category",
    ["tops", "bottoms", "one-pieces"]
)
@patch("model.inference.get_pipeline")
def test_supported_categories(mock_get_pipeline, category):
    """All supported model categories should work."""

    expected_image = create_test_image("yellow")

    mock_pipeline = MagicMock()
    mock_pipeline.return_value.images = [expected_image]

    mock_get_pipeline.return_value = mock_pipeline

    result = run_inference(
        person_image=create_test_image(),
        garment_image=create_test_image(),
        category=category
    )

    assert isinstance(result, Image.Image)
    mock_pipeline.assert_called_once()


# --------------------------------------------------
# TEST 6: MODEL INFERENCE ERROR
# --------------------------------------------------

@patch("model.inference.get_pipeline")
def test_pipeline_error(mock_get_pipeline):
    """Pipeline errors should be propagated."""

    mock_pipeline = MagicMock()
    mock_pipeline.side_effect = RuntimeError(
        "Model inference failed"
    )

    mock_get_pipeline.return_value = mock_pipeline

    with pytest.raises(RuntimeError):
        run_inference(
            person_image=create_test_image(),
            garment_image=create_test_image(),
            category="tops"
        )


# --------------------------------------------------
# TEST 7: MODEL RETURNS NO IMAGE
# --------------------------------------------------

@patch("model.inference.get_pipeline")
def test_pipeline_returns_no_images(mock_get_pipeline):
    """Inference should reject an empty model result."""

    mock_pipeline = MagicMock()
    mock_pipeline.return_value.images = []

    mock_get_pipeline.return_value = mock_pipeline

    with pytest.raises((ValueError, RuntimeError)):
        run_inference(
            person_image=create_test_image(),
            garment_image=create_test_image(),
            category="tops"
        )
