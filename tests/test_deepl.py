import io
import json
import urllib.error

import pytest

from livesub import translate
from livesub.translate import DeepLTranslator


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_free_key_uses_free_endpoint_and_json_body(monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout):
        seen["url"] = req.full_url
        seen["auth"] = req.get_header("Authorization")
        seen["body"] = json.loads(req.data)
        return FakeResponse(json.dumps({"translations": [{"text": "Merhaba"}]}).encode())

    monkeypatch.setattr(translate.urllib.request, "urlopen", fake_urlopen)
    tr = DeepLTranslator("en", "tr", api_key="abc:fx")
    assert tr.translate("Hello") == "Merhaba"
    assert seen["url"] == "https://api-free.deepl.com/v2/translate"
    assert seen["auth"] == "DeepL-Auth-Key abc:fx"
    assert seen["body"] == {"text": ["Hello"], "source_lang": "EN", "target_lang": "TR"}


def test_paid_key_uses_paid_endpoint():
    assert DeepLTranslator("en", "tr", api_key="abc").url == "https://api.deepl.com/v2/translate"


def test_missing_key_explains_how_to_get_one(monkeypatch):
    monkeypatch.delenv("DEEPL_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="--deepl-key"):
        DeepLTranslator("en", "tr", api_key="")


def test_quota_error_is_readable(monkeypatch):
    def fake_urlopen(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 456, "Quota", {}, None)

    monkeypatch.setattr(translate.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(RuntimeError, match="quota"):
        DeepLTranslator("en", "tr", api_key="abc:fx").translate("Hello")
