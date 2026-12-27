"""Persist only model IDs for the image description model."""

from pydantic import ValidationError
import pytest

from deepglottt.services.config.image_description import ImageDescriptionModelSelection
from deepglottt.services.config.runtime_settings import RuntimeSettingsService

SELECTION = {"profile_id": "pictures", "model_id": "vision"}


def test_selection_survives_other_changes_and_can_be_cleared(tmp_path):
    service = RuntimeSettingsService(tmp_path / "settings", process_env={})
    settings = service.load_document_parsing()
    assert settings["image_description_model"] is None
    service.save_document_parsing({**settings, "image_description_model": SELECTION})
    service.save_mineru({"language": "en"})
    settings = service.load_document_parsing()
    assert settings["image_description_model"] == SELECTION
    service.save_document_parsing({**settings, "image_description_model": None})
    assert service.load_document_parsing()["image_description_model"] is None


@pytest.mark.parametrize(
    "selection",
    [
        {"profile_id": "pictures"},
        {"profile_id": " ", "model_id": "vision"},
        {**SELECTION, "api_key": "must-not-be-accepted"},
    ],
)
def test_model_selection_rejects_incomplete_ids_and_credentials(selection):
    with pytest.raises(ValidationError):
        ImageDescriptionModelSelection.model_validate(selection)
