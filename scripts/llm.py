#!/usr/bin/env python3
"""Model-bağımsız LLM istemcisi.

Uygulama hangi modelle konuşacağını koddan değil, depo kökündeki
config.json dosyasından öğrenir. Desteklenen sağlayıcılar:

  ollama      : yerelde çalışan Ollama (http://localhost:11434)
  huggingface : Hugging Face Inference (router.huggingface.co, HF_TOKEN gerekir)
  openai      : OpenAI veya OpenAI-uyumlu her uç nokta (Groq, Together, vLLM...)
  anthropic   : Claude API (Messages API, ANTHROPIC_API_KEY gerekir)

config.json örneği için config.ornek.json dosyasına bakın. API anahtarları
config'e yazılabilir ama tavsiye edilen ortam değişkenidir (config'te
"api_key_env" alanı hangi değişkenin okunacağını söyler).

Bilinçli olarak yalnız standart kütüphane kullanılır (urllib) — uygulamanın
kurulum bağımlılığı yoktur; sağlayıcı değiştirmek config değiştirmektir.
"""
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

CONFIG_YOLU = Path(__file__).parent.parent / "config.json"

VARSAYILANLAR = {
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "model": "qwen2.5:7b",
        "api_key_env": None,
    },
    "huggingface": {
        "base_url": "https://router.huggingface.co/v1",
        "model": "Qwen/Qwen2.5-72B-Instruct",
        "api_key_env": "HF_TOKEN",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "api_key_env": "OPENAI_API_KEY",
    },
    "anthropic": {
        "base_url": "https://api.anthropic.com",
        "model": "claude-opus-4-8",
        "api_key_env": "ANTHROPIC_API_KEY",
    },
}


class LLMHatasi(RuntimeError):
    pass


def _config_yukle():
    if CONFIG_YOLU.exists():
        cfg = json.loads(CONFIG_YOLU.read_text("utf-8"))
    else:
        cfg = {"saglayici": "ollama"}
    saglayici = cfg.get("saglayici", "ollama")
    if saglayici not in VARSAYILANLAR:
        raise LLMHatasi(
            f"bilinmeyen sağlayıcı: {saglayici} "
            f"(geçerli: {', '.join(VARSAYILANLAR)})"
        )
    ayar = dict(VARSAYILANLAR[saglayici])
    ayar.update({k: v for k, v in cfg.items() if v is not None})
    ayar["saglayici"] = saglayici
    return ayar


def _anahtar(ayar):
    if ayar.get("api_key"):
        return ayar["api_key"]
    env = ayar.get("api_key_env")
    if env:
        deger = os.environ.get(env)
        if not deger:
            raise LLMHatasi(
                f"{ayar['saglayici']} için API anahtarı yok: {env} ortam "
                f"değişkenini ayarlayın veya config.json'a 'api_key' yazın"
            )
        return deger
    return None


def _http_post(url, headers, body, timeout=180):
    veri = json.dumps(body).encode("utf-8")
    istek = urllib.request.Request(
        url, data=veri,
        headers={"Content-Type": "application/json", **headers},
    )
    try:
        with urllib.request.urlopen(istek, timeout=timeout) as yanit:
            return json.loads(yanit.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detay = e.read().decode("utf-8", "replace")[:500]
        raise LLMHatasi(f"HTTP {e.code} — {url}\n{detay}") from e
    except urllib.error.URLError as e:
        raise LLMHatasi(
            f"bağlantı kurulamadı: {url} ({e.reason}) — "
            f"Ollama kullanıyorsanız 'ollama serve' çalışıyor mu?"
        ) from e


def sor(sistem: str, kullanici: str, max_tokens: int = 2048) -> str:
    """Tek soru-cevap turu; sağlayıcıdan bağımsız düz metin döner."""
    ayar = _config_yukle()
    s = ayar["saglayici"]

    if s == "anthropic":
        # Claude Messages API (REST)
        govde = {
            "model": ayar["model"],
            "max_tokens": max_tokens,
            "system": sistem,
            "messages": [{"role": "user", "content": kullanici}],
        }
        yanit = _http_post(
            ayar["base_url"].rstrip("/") + "/v1/messages",
            {
                "x-api-key": _anahtar(ayar),
                "anthropic-version": "2023-06-01",
            },
            govde,
        )
        if yanit.get("stop_reason") == "refusal":
            raise LLMHatasi("model isteği reddetti (refusal)")
        return "".join(
            b.get("text", "") for b in yanit.get("content", [])
            if b.get("type") == "text"
        )

    # ollama / huggingface / openai — hepsi OpenAI-uyumlu chat completions
    govde = {
        "model": ayar["model"],
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": sistem},
            {"role": "user", "content": kullanici},
        ],
    }
    basliklar = {}
    anahtar = _anahtar(ayar)
    if anahtar:
        basliklar["Authorization"] = f"Bearer {anahtar}"
    yanit = _http_post(
        ayar["base_url"].rstrip("/") + "/chat/completions", basliklar, govde
    )
    try:
        return yanit["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as e:
        raise LLMHatasi(f"beklenmeyen yanıt biçimi: {str(yanit)[:300]}") from e


def json_sor(sistem: str, kullanici: str, max_tokens: int = 2048) -> dict:
    """Cevabı JSON olarak isteyip ayrıştırır; kod bloğu sargılarını temizler."""
    metin = sor(
        sistem + "\nYalnızca geçerli JSON döndür; başka hiçbir şey yazma.",
        kullanici, max_tokens,
    )
    metin = metin.strip()
    if metin.startswith("```"):
        metin = metin.split("\n", 1)[1] if "\n" in metin else metin
        metin = metin.rsplit("```", 1)[0]
    try:
        return json.loads(metin)
    except json.JSONDecodeError:
        # ilk { ile son } arasını dene
        b, s = metin.find("{"), metin.rfind("}")
        if b != -1 and s > b:
            return json.loads(metin[b:s + 1])
        raise LLMHatasi(f"model JSON döndürmedi: {metin[:300]}")


def bilgi() -> str:
    ayar = _config_yukle()
    return f"{ayar['saglayici']} / {ayar['model']} ({ayar['base_url']})"


if __name__ == "__main__":
    import sys
    print("aktif yapılandırma:", bilgi())
    if len(sys.argv) > 1:
        print(sor("Kısa ve net cevap ver.", " ".join(sys.argv[1:])))
