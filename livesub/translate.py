"""Translation back ends.

* opus:  free, offline, good quality (Helsinki-NLP OPUS-MT models, ~300 MB per language pair,
         downloaded once on first use). Default.
* argos: free, offline, lighter but noticeably weaker (pip install "livesub[argos]").
* deepl: best quality, needs DEEPL_API_KEY (the free tier is enough for subtitles).
* none:  no translation, just mirror the recognised text.
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.error
import urllib.request
from collections import OrderedDict
from typing import Callable, Protocol


class Translator(Protocol):
    name: str

    def translate(self, text: str) -> str: ...


class NoopTranslator:
    name = "none"

    def translate(self, text: str) -> str:
        return text


_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")


def split_sentences(text: str) -> list[str]:
    """MT models sometimes drop a short sentence when given several; translate them one by one."""
    return [s for s in _SENTENCE_END.split(text.strip()) if s]


class OpusTranslator:
    name = "opus"

    def __init__(self, src: str, tgt: str, log: Callable[[str], None] = print):
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
        try:
            import torch
            from transformers import MarianMTModel, MarianTokenizer
        except ImportError as exc:
            raise RuntimeError("OPUS-MT needs: pip install transformers sentencepiece torch") from exc

        self._torch = torch
        candidates = [f"Helsinki-NLP/opus-mt-tc-big-{src}-{tgt}", f"Helsinki-NLP/opus-mt-{src}-{tgt}"]
        last_error: Exception | None = None
        loaded = False
        # Pass 1: already-downloaded models only (fast, works offline). Pass 2: download.
        for local_only in (True, False):
            for name in candidates:
                try:
                    if not local_only:
                        log(f"Downloading translation model {name} (one time only)...")
                    self._tok = MarianTokenizer.from_pretrained(name, local_files_only=local_only)
                    self._model = MarianMTModel.from_pretrained(name, local_files_only=local_only).eval()
                    self.model_name = name
                    loaded = True
                    break
                except Exception as exc:  # not cached / no model for this pair: try the next option
                    last_error = exc
            if loaded:
                break
        if not loaded:
            raise RuntimeError(f"No OPUS-MT model for {src} -> {tgt}. Try --translator deepl.") from last_error
        # Everything is on disk now; stop generate() from checking the Hub on every call.
        os.environ["HF_HUB_OFFLINE"] = "1"
        self._lock = threading.Lock()
        self.translate("Hello.")  # warm up so the first real subtitle is not slow

    def translate(self, text: str) -> str:
        sentences = split_sentences(text)
        if not sentences:
            return ""
        with self._lock, self._torch.inference_mode():
            batch = self._tok(sentences, return_tensors="pt", padding=True, truncation=True, max_length=256)
            out = self._model.generate(**batch, num_beams=2, max_length=256)
        return " ".join(self._tok.batch_decode(out, skip_special_tokens=True)).strip()


class ArgosTranslator:
    name = "argos"

    def __init__(self, src: str, tgt: str, log: Callable[[str], None] = print):
        try:
            import argostranslate.package as package
        except ImportError as exc:
            raise RuntimeError('Argos needs: pip install "livesub[argos]"') from exc
        import argostranslate.translate as translate

        self._translate = translate
        self.src, self.tgt = src, tgt
        if not self._installed(src, tgt):
            log(f"Downloading offline translation model {src} -> {tgt} (one time only)...")
            self._install(package, src, tgt, log)
        self._lock = threading.Lock()

    def _installed(self, src: str, tgt: str) -> bool:
        langs = {lang.code: lang for lang in self._translate.get_installed_languages()}
        return src in langs and tgt in langs and langs[src].get_translation(langs[tgt]) is not None

    @staticmethod
    def _install(package, src: str, tgt: str, log) -> None:
        package.update_package_index()
        available = package.get_available_packages()

        def find(a: str, b: str):
            return next((p for p in available if p.from_code == a and p.to_code == b), None)

        direct = find(src, tgt)
        chain = [direct] if direct else [find(src, "en"), find("en", tgt)]
        if any(p is None for p in chain):
            raise RuntimeError(f"No offline model for {src} -> {tgt}. Try --translator deepl.")
        for pkg in chain:
            log(f"  installing {pkg.from_code} -> {pkg.to_code} ...")
            package.install_from_path(pkg.download())

    def translate(self, text: str) -> str:
        with self._lock:  # Argos models are not guaranteed thread-safe
            return self._translate.translate(text, self.src, self.tgt)


class DeepLTranslator:
    name = "deepl"

    def __init__(self, src: str, tgt: str, api_key: str | None = None):
        self.api_key = api_key or os.environ.get("DEEPL_API_KEY", "")
        if not self.api_key:
            raise RuntimeError(
                "DeepL needs an API key: livesub run --translator deepl --deepl-key YOUR_KEY "
                "(free key: https://www.deepl.com/pro-api)"
            )
        host = "api-free.deepl.com" if self.api_key.endswith(":fx") else "api.deepl.com"
        self.url = f"https://{host}/v2/translate"
        self.src, self.tgt = src.upper(), tgt.upper()

    def translate(self, text: str) -> str:
        body = json.dumps({"text": [text], "source_lang": self.src, "target_lang": self.tgt}).encode("utf-8")
        req = urllib.request.Request(
            self.url,
            data=body,
            headers={"Authorization": f"DeepL-Auth-Key {self.api_key}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read().decode("utf-8"))["translations"][0]["text"]
        except urllib.error.HTTPError as exc:
            hints = {403: "the DeepL key is wrong", 456: "the monthly DeepL character quota is used up"}
            raise RuntimeError(f"DeepL error {exc.code}: {hints.get(exc.code, exc.reason)}") from exc

    def check(self) -> None:
        """Fail early with a clear message if the key does not work."""
        req = urllib.request.Request(self.url.replace("/translate", "/usage"), headers={"Authorization": f"DeepL-Auth-Key {self.api_key}"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                usage = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"DeepL rejected the key (HTTP {exc.code}). Check it at https://www.deepl.com/your-account/keys") from exc
        used, limit = usage.get("character_count", 0), usage.get("character_limit", 0)
        self.usage = f"{used:,} / {limit:,} characters used this month" if limit else ""


class CachedTranslator:
    """Games repeat lines (menus, barks); never translate the same line twice."""

    def __init__(self, inner: Translator, size: int = 1024):
        self.inner = inner
        self.name = inner.name
        self._cache: OrderedDict[str, str] = OrderedDict()
        self._size = size
        self._lock = threading.Lock()

    def translate(self, text: str) -> str:
        with self._lock:
            if text in self._cache:
                self._cache.move_to_end(text)
                return self._cache[text]
        result = self.inner.translate(text)
        with self._lock:
            self._cache[text] = result
            if len(self._cache) > self._size:
                self._cache.popitem(last=False)
        return result


def make_translator(
    name: str, src: str, tgt: str, log: Callable[[str], None] = print, deepl_key: str | None = None
) -> Translator:
    name = name.lower()
    if name == "none" or src == tgt:
        return NoopTranslator()
    if name == "opus":
        return CachedTranslator(OpusTranslator(src, tgt, log))
    if name == "argos":
        return CachedTranslator(ArgosTranslator(src, tgt, log))
    if name == "deepl":
        deepl = DeepLTranslator(src, tgt, deepl_key)
        deepl.check()
        if deepl.usage:
            log(f"DeepL: {deepl.usage}")
        return CachedTranslator(deepl)
    raise ValueError(f"Unknown translator '{name}'. Use opus, argos, deepl or none.")
