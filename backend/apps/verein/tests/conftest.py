import pytest
from django.core.files.storage import FileSystemStorage

from apps.verein.models import OrgaPerson


@pytest.fixture(autouse=True)
def _foto_storage_lokal(tmp_path):
    feld = OrgaPerson._meta.get_field("foto")
    original = feld.storage
    feld.storage = FileSystemStorage(location=str(tmp_path), base_url="/media-test/")
    yield
    feld.storage = original
