import os
import sys
import tempfile
from pathlib import Path

# Tests never call a real model or download anything.
_tmp = Path(tempfile.mkdtemp(prefix="privacylens-test-"))
os.environ.update({
    "LLM_BACKEND": "rules",
    "EMBED_BACKEND": "hash",
    "DB_PATH": str(_tmp / "test.db"),
    "CHROMA_PATH": str(_tmp / "chroma"),
    "UPLOAD_DIR": str(_tmp / "uploads"),
    "RATE_LIMIT_PER_MINUTE": "0",
    "MAX_CONCURRENCY": "4",
})
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "samples" / "sample_privacy_policy.txt"


@pytest.fixture
def sample_text() -> str:
    return SAMPLE.read_text()


@pytest.fixture
def sample_sections(sample_text):
    from app.ingest.parse import parse_text

    return [vars(s) for s in parse_text(sample_text).sections]
