"""Proveedores API opcionales de pago: Claude, ElevenLabs, WaveSpeed,
Higgsfield. Las claves viven SOLO en config.json de la PC de Freddy o en
variables de entorno. Nunca se pegan en chats, nunca se registran en logs
ni se devuelven por la API.

REGLA FASE 1 (dura): ningun proveedor de pago se activa solo por tener una
clave puesta. Hacen falta DOS cosas: apis.enabled=true en config.json Y la
clave del proveedor. Por defecto enabled=false, asi que con la config de
fabrica es imposible gastar un centavo por accidente. Cada llamada de pago
registra su gasto estimado en output/gastos-api.json.
"""
import json, os, re, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LEDGER = ROOT / "output" / "gastos-api.json"

# Precios verificados 14-dic-2026 (pueden cambiar; el estimador avisa).
# Fuente: paginas publicas de precios de cada proveedor, revisadas al
# construir la herramienta. NO reverificados contra facturacion real:
# el Cost Monitor los presenta como estimaciones, no como cargos.
PRICES = {
    "claude_haiku_in": 0.10, "claude_haiku_out": 0.50,      # por 1M tokens
    "claude_sonnet_in": 2.00, "claude_sonnet_out": 10.00,   # por 1M tokens
    "eleven_flash_1k": 0.04, "eleven_v4_1k": 0.08,          # por 1,000 caracteres
    "wavespeed_image_cheap": 0.005, "wavespeed_image_mid": 0.02,
    "wavespeed_image_pro": 0.04,                            # por imagen
    "wavespeed_video_s": 0.045, "higgsfield_video_s": 0.038,  # por segundo
}
PRICES_META = {
    "fecha": "2026-12-14",
    "fuente": "paginas publicas de precios de cada proveedor",
    "nota": "estimaciones para planificar; no reverificadas contra "
            "facturacion real y pueden cambiar sin aviso",
    "moneda": "USD",
}

# nombre -> (campo de clave en apis, etiqueta, para que sirve)
PAID_PROVIDERS = {
    "claude": ("claude_key", "Claude (guion)", "guion"),
    "elevenlabs": ("elevenlabs_key", "ElevenLabs (voz)", "voz"),
    "wavespeed": ("wavespeed_key", "WaveSpeed (imagen)", "imagen"),
    "higgsfield": ("higgsfield_key", "Higgsfield (clips)", "video"),
}
_ENV_KEYS = {"claude_key": "ANTHROPIC_API_KEY",
             "elevenlabs_key": "ELEVENLABS_API_KEY",
             "wavespeed_key": "WAVESPEED_API_KEY",
             "higgsfield_key": "HIGGSFIELD_API_KEY"}


class PaidProviderDisabled(RuntimeError):
    """Proveedor de pago bloqueado por la regla Fase 1 (enabled=false o sin clave)."""


def api_cfg(cfg):
    """Config de APIs con claves resueltas (config o entorno) y el
    interruptor maestro 'enabled' (False por defecto, siempre)."""
    a = dict((cfg or {}).get("apis", {}) or {})
    for key, env in _ENV_KEYS.items():
        a[key] = os.environ.get(env) or a.get(key, "")
    a["enabled"] = a.get("enabled") is True
    return a


def paid_enabled(cfg):
    return api_cfg(cfg)["enabled"]


def require_paid(cfg, provider):
    """Puerta unica de los proveedores de pago. Devuelve api_cfg o lanza
    PaidProviderDisabled en espanol. Sin enabled=true NO hay llamada,
    aunque la clave este puesta."""
    if provider not in PAID_PROVIDERS:
        raise PaidProviderDisabled(f"Proveedor de pago desconocido: {provider}")
    key_field, label, _ = PAID_PROVIDERS[provider]
    a = api_cfg(cfg)
    if not a["enabled"]:
        raise PaidProviderDisabled(
            f"{label} esta DESACTIVADO: las APIs de pago estan apagadas "
            "(apis.enabled=false en config.json). No se gasto nada. "
            "Activalas solo si tu lo decides, con el interruptor de "
            "Ajustes; mientras tanto se usa la ruta gratis local.")
    if not a.get(key_field):
        raise PaidProviderDisabled(
            f"Falta la clave de {label} en config.json (campo "
            f"apis.{key_field}). La clave se pone solo en tu PC, "
            "nunca en un chat.")
    return a


_SECRET_RE = [
    (re.compile(r"sk-[A-Za-z0-9_\-]{8,}"), "[OCULTO]"),
    (re.compile(r"(?i)(api[_-]?key|clave|token|secret|authorization|xi-api-key)"
                r"(\s*[:=]\s*)\S+"), r"\1\2[OCULTO]"),
    (re.compile(r"Bearer\s+\S+"), "Bearer [OCULTO]"),
    (re.compile(r"Key\s+[A-Za-z0-9:_\-]{12,}"), "Key [OCULTO]"),
]


def redact_secrets(text):
    """Quita cualquier cosa que parezca una clave de un texto/log/error."""
    out = str(text)
    for pattern, repl in _SECRET_RE:
        out = pattern.sub(repl, out)
    return out


def safe_api_cfg(cfg):
    """api_cfg sin valores de clave: solo puesta/vacia. Para UI y reportes."""
    a = api_cfg(cfg)
    safe = {k: v for k, v in a.items() if k not in _ENV_KEYS}
    for key in _ENV_KEYS:
        safe[key] = "puesta (oculta)" if a.get(key) else ""
    return safe


def test_provider(name, cfg):
    """Estado real de un proveedor SIN gastar creditos.

    No se hace ninguna llamada de red: una prueba de autenticacion en vivo
    podria consumir creditos segun el proveedor, asi que con clave puesta
    y activado el estado honesto es not_verified (configurado, sin probar
    en vivo para no cobrar).
    """
    if name not in PAID_PROVIDERS:
        return {"id": name, "state": "error",
                "detail": f"proveedor desconocido: {name}",
                "fix_es": "Proveedores validos: " + ", ".join(PAID_PROVIDERS)}
    key_field, label, purpose = PAID_PROVIDERS[name]
    a = api_cfg(cfg)
    has_key = bool(a.get(key_field))
    base = {"id": name, "label_es": label, "purpose": purpose,
            "enabled": a["enabled"], "key_set": has_key}
    if not a["enabled"]:
        return {**base, "state": "configuration_required",
                "detail": "APIs de pago desactivadas (apis.enabled=false); "
                          + ("hay clave puesta pero no se usara"
                             if has_key else "sin clave"),
                "fix_es": "Si quieres usarlo, activa las APIs de pago en "
                          "Ajustes sabiendo que cada uso cuesta dinero."}
    if not has_key:
        return {**base, "state": "configuration_required",
                "detail": "activado pero sin clave",
                "fix_es": f"Pon la clave en config.json (apis.{key_field}), "
                          "solo en tu PC, nunca en un chat."}
    extra = ""
    if name == "elevenlabs" and not a.get("elevenlabs_voice_id"):
        return {**base, "state": "configuration_required",
                "detail": "clave puesta pero falta elevenlabs_voice_id",
                "fix_es": "Elige una voz en elevenlabs.io y pon su ID en "
                          "config.json (apis.elevenlabs_voice_id)."}
    return {**base, "state": "not_verified",
            "detail": "clave puesta y activado; autenticacion en vivo NO "
                      "probada para no gastar creditos" + extra,
            "fix_es": ""}


def provider_states(cfg):
    """Tarjetas de proveedor para el Model Manager, con estados reales."""
    return [test_provider(name, cfg) for name in PAID_PROVIDERS]


def estimate(minutes=10, scenes=60, mode="barato"):
    """Costo estimado por video segun modo de calidad (USD, ver PRICES_META)."""
    chars = minutes * 900            # ~900 caracteres por minuto narrado
    if mode == "gratis":
        return {"guion_claude": 0, "voz": 0, "imagenes": 0, "clips_video": 0,
                "total": 0, "moneda": "USD", "precios_fecha": PRICES_META["fecha"]}
    if mode == "barato":
        guion = 3000/1e6*PRICES["claude_haiku_in"] + 4000/1e6*PRICES["claude_haiku_out"]
        voz = chars/1000*PRICES["eleven_flash_1k"]
        imgs = scenes*PRICES["wavespeed_image_cheap"]
        clips = 0
    else:  # pro
        guion = 3000/1e6*PRICES["claude_sonnet_in"] + 4000/1e6*PRICES["claude_sonnet_out"]
        voz = chars/1000*PRICES["eleven_v4_1k"]
        imgs = scenes*PRICES["wavespeed_image_pro"]
        clips = 6*5*PRICES["higgsfield_video_s"]   # solo 6 clips gancho de 5s
    total = guion + voz + imgs + clips
    return {"guion_claude": round(guion, 3), "voz": round(voz, 2),
            "imagenes": round(imgs, 2), "clips_video": round(clips, 2),
            "total": round(total, 2), "moneda": "USD",
            "precios_fecha": PRICES_META["fecha"]}


def read_ledger():
    """Entradas del registro de gasto. Archivo ausente/corrupto -> []."""
    try:
        if LEDGER.exists():
            data = json.loads(LEDGER.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
    except Exception:
        pass
    return []


def ledger_totals():
    by_provider, total = {}, 0.0
    entries = read_ledger()
    for entry in entries:
        try:
            amount = float(entry.get("usd", 0))
        except Exception:
            continue
        provider = str(entry.get("proveedor", "desconocido"))
        by_provider[provider] = round(by_provider.get(provider, 0.0) + amount, 4)
        total += amount
    return {"total": round(total, 4), "by_provider": by_provider,
            "entries": len(entries), "moneda": "USD",
            "archivo": "output/gastos-api.json"}


def cost_summary(cfg, minutes=10, scenes=60):
    """Datos del Cost Monitor: local/gratis = $0, estimaciones de pago
    justificadas con fecha de precios, y gasto real registrado."""
    return {
        "apis_enabled": paid_enabled(cfg),
        "local": {"total": 0, "moneda": "USD",
                  "detalle": "ComfyUI/FLUX, Ollama y FFmpeg en tu PC: $0"},
        "free": {"total": 0, "moneda": "USD",
                 "detalle": "edge-tts y packs: $0"},
        "paid_estimates": {mode: estimate(minutes, scenes, mode)
                           for mode in ("gratis", "barato", "pro")},
        "ledger": ledger_totals(),
        "prices": PRICES_META,
        "providers": provider_states(cfg),
    }


def log_spend(provider, amount, note=""):
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    data = read_ledger()
    data.append({"fecha": time.strftime("%Y-%m-%d %H:%M"), "proveedor": provider,
                 "usd": round(amount, 4), "nota": redact_secrets(note)[:120]})
    LEDGER.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _post(url, body, headers, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **headers})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())

def _get(url, headers, timeout=60):
    req = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(req, timeout=timeout).read()

# ---------- Claude: guion ----------
def claude_script(cfg, title, lang, minutes=10):
    a = require_paid(cfg, "claude")
    model = a.get("claude_model", "claude-haiku-5-5")
    prompt = (f"Write an ORIGINAL faceless YouTube script in language '{lang}'.\n"
              f"Title: {title}\nLength: about {minutes} minutes "
              f"({minutes*150} words of narration).\nFormat exactly:\n"
              "# Chapter Name\n[IMG: visual prompt, stickman character Mr. Taro] "
              "Narration sentence(s).\nOne [IMG:] line per scene, 6-10 seconds "
              "of narration each. Strong hook in the first 30 seconds. "
              "Do not copy any existing video. Facts must be real; if unsure, "
              "say less rather than invent numbers.")
    out = _post("https://api.anthropic.com/v1/messages",
                {"model": model, "max_tokens": 8000,
                 "messages": [{"role": "user", "content": prompt}]},
                {"x-api-key": a["claude_key"], "anthropic-version": "2023-06-01"},
                timeout=600)
    text = "".join(b.get("text", "") for b in out.get("content", []))
    usage = out.get("usage", {})
    tier = "sonnet" if "sonnet" in model else "haiku"
    cost = (usage.get("input_tokens", 0)/1e6*PRICES[f"claude_{tier}_in"] +
            usage.get("output_tokens", 0)/1e6*PRICES[f"claude_{tier}_out"])
    log_spend("claude", cost, title[:60])
    return text.strip() or None

# ---------- ElevenLabs: voz ----------
def elevenlabs_voice(cfg, text, out_mp3):
    a = require_paid(cfg, "elevenlabs")
    voice_id = a.get("elevenlabs_voice_id", "")
    if not voice_id:
        raise RuntimeError("Falta elevenlabs_voice_id en config.json (elige una voz en elevenlabs.io)")
    model = a.get("elevenlabs_model", "eleven_flash_v2_5")
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        data=json.dumps({"text": text, "model_id": model}).encode(),
        headers={"Content-Type": "application/json", "xi-api-key": a["elevenlabs_key"],
                 "Accept": "audio/mpeg"})
    Path(out_mp3).write_bytes(urllib.request.urlopen(req, timeout=180).read())
    rate = PRICES["eleven_flash_1k"] if "flash" in model or "turbo" in model else PRICES["eleven_v4_1k"]
    log_spend("elevenlabs", len(text)/1000*rate, f"{len(text)} caracteres")

# ---------- WaveSpeed: imagen ----------
def wavespeed_image(cfg, prompt, out_png, aspect="16:9"):
    a = require_paid(cfg, "wavespeed")
    model = a.get("wavespeed_image_model", "bytedance/seedream-v5.5")
    headers = {"Authorization": f"Bearer {a['wavespeed_key']}"}
    out = _post(f"https://api.wavespeed.ai/api/v3/{model}",
                {"prompt": prompt, "aspect_ratio": aspect}, headers)
    data = out.get("data", out)
    for _ in range(90):
        outputs = data.get("outputs") or []
        if outputs:
            Path(out_png).write_bytes(_get(outputs[0], {}))
            log_spend("wavespeed", PRICES["wavespeed_image_mid"], model)
            return
        status = data.get("status", "")
        if status in ("failed", "error"):
            raise RuntimeError(redact_secrets(f"WaveSpeed fallo: {data}"))
        time.sleep(2)
        data = json.loads(_get(
            f"https://api.wavespeed.ai/api/v3/predictions/{data['id']}/result",
            headers)).get("data", {})
    raise RuntimeError("WaveSpeed tardo demasiado en una imagen")

# ---------- Higgsfield: clip de video (ganchos) ----------
def higgsfield_clip(cfg, prompt, out_mp4, seconds=5, aspect="16:9"):
    a = require_paid(cfg, "higgsfield")
    model = a.get("higgsfield_video_model", "wan-3-0/text-to-video")
    headers = {"Authorization": f"Key {a['higgsfield_key']}"}
    out = _post(f"https://api.higgsfield.ai/{model}",
                {"prompt": prompt, "duration": seconds, "aspect_ratio": aspect},
                headers)
    status_url = out.get("status_url")
    for _ in range(150):
        time.sleep(4)
        data = json.loads(_get(status_url, headers))
        url = (data.get("video", {}) or {}).get("url") or data.get("output_url")
        if url:
            Path(out_mp4).write_bytes(_get(url, {}, timeout=300))
            log_spend("higgsfield", seconds*PRICES["higgsfield_video_s"], model)
            return
        if data.get("status") in ("failed", "error"):
            raise RuntimeError(redact_secrets(f"Higgsfield fallo: {data}"))
    raise RuntimeError("Higgsfield tardo demasiado en un clip")
