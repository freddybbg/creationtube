"""Guardas de produccion de CreatorTube (Fase 1).

Regla central: en modo produccion (el de por defecto) NUNCA se marca como
bueno un video con imagenes de respaldo (placeholder), narracion de tono
sine, JSON crudo o prompts [IMG:] dentro de la narracion/subtitulos,
escenas vacias o gigantes, ni prompts copiados de la narracion.

Todas las funciones son puras (sin disco, sin red) y testeables.
Los errores salen en espanol claro, con pista de recuperacion.
"""
import difflib
import json
import re

MAX_SCENE_WORDS = 120          # mismo limite historico de app.build()
MIN_SCENE_WORDS = 1
MAX_PROMPT_CHARS = 1200
MODES = ("production", "diagnostic")

# Fuentes de assets prohibidas en produccion.
PLACEHOLDER_SOURCES = {"placeholder", "respaldo", "pillow", "stickman-placeholder"}
TONE_SOURCES = {"demo", "demo-tone", "tone", "sine", "tono"}

_JSON_HINTS = ('{"pack"', '{"scenes"', '{"narration"', '"visual_prompt"',
               '"narration":', '"chapter":')
_IMG_RE = re.compile(r"\[\s*IMG\s*:", re.I)
_FENCE_RE = re.compile(r"```")
# Objeto JSON suelto: { ... "clave": ... } aunque no sea el pack completo.
_JSON_OBJ_RE = re.compile(r"\{\s*\"[A-Za-z_][\w-]*\"\s*:")


class ProductionGuardError(ValueError):
    """Bloqueo de produccion: mensaje en espanol + como recuperarse."""

    def __init__(self, message_es, hint_es="", code="guard", scene_index=None):
        self.message_es = message_es
        self.hint_es = hint_es
        self.code = code
        self.scene_index = scene_index
        text = message_es
        if scene_index is not None:
            text = f"Escena {scene_index + 1}: {text}"
        if hint_es:
            text = f"{text} {hint_es}"
        super().__init__(text)

    def to_dict(self):
        return {"error": str(self), "detail_es": self.message_es,
                "hint_es": self.hint_es, "code": self.code,
                "scene_index": self.scene_index}


def _norm(text):
    return " ".join(re.findall(r"[a-z0-9áéíóúñü]+", (text or "").lower()))


def detect_json_leakage(text):
    """Devuelve lista de codigos si el texto parece JSON/codigo interno."""
    if not text:
        return []
    found = []
    if _FENCE_RE.search(text):
        found.append("code_fence")
    low = text.lower()
    if any(h in low for h in _JSON_HINTS):
        found.append("json_pack")
    elif _JSON_OBJ_RE.search(text):
        found.append("json_object")
    # Texto que ES json valido (objeto o lista) pegado como narracion.
    stripped = text.strip()
    if stripped[:1] in "{[" and stripped[-1:] in "}]":
        try:
            json.loads(stripped)
            if "json_object" not in found:
                found.append("json_object")
        except Exception:
            pass
    return found


def detect_img_leakage(text):
    """[IMG: ...] dentro de narracion/subtitulos = prompt filtrado."""
    return bool(text and _IMG_RE.search(text))


def check_narration(text, scene_index=None):
    """Lista de ProductionGuardError para una narracion (vacia = ok)."""
    errors = []
    narration = (text or "").strip()
    if not narration:
        errors.append(ProductionGuardError(
            "La narracion esta vacia.",
            "Escribe el texto que se va a escuchar en esta escena.",
            code="empty_narration", scene_index=scene_index))
        return errors
    if detect_json_leakage(narration):
        errors.append(ProductionGuardError(
            "La narracion contiene codigo interno (JSON) en vez de texto "
            "para escuchar. No renderizo basura.",
            "Vuelve a pegar el pack completo en formato Title/# Chapter/"
            "[IMG: prompt] narracion, o regenera el guion.",
            code="json_leakage", scene_index=scene_index))
    if detect_img_leakage(narration):
        errors.append(ProductionGuardError(
            "La narracion contiene un prompt [IMG:] que se escucharia en "
            "el video.",
            "Deja el [IMG: ...] solo al principio de la linea de la escena "
            "y la narracion despues, sin corchetes.",
            code="img_leakage", scene_index=scene_index))
    words = len(narration.split())
    if words > MAX_SCENE_WORDS:
        errors.append(ProductionGuardError(
            f"La escena tiene {words} palabras (maximo {MAX_SCENE_WORDS}); "
            "parece que el guion llego mal formado o sin dividir.",
            "Divide la escena en escenas de 6-10 segundos, una por [IMG:].",
            code="scene_too_long", scene_index=scene_index))
    return errors


def prompt_is_narration_copy(prompt, narration, strict=False):
    """True si el prompt visual es (casi) una copia de la narracion.

    strict=True (guion estructurado de Ollama): tambien bloquea solapes
    altos de vocabulario. strict=False (pack): solo copia exacta o casi,
    porque el pack historico deriva el prompt de la narracion cuando no
    hay [IMG:] y pipeline.py lo reescribe como descripcion visual.
    """
    p, n = _norm(prompt), _norm(narration)
    if not p or not n:
        return False
    if p == n:
        return True
    if difflib.SequenceMatcher(None, p, n).ratio() > 0.92:
        return True
    if strict:
        pw, nw = set(p.split()), set(n.split())
        if pw and nw and len(pw & nw) / max(len(pw), len(nw)) > 0.8:
            return True
    return False


def check_scene(scene, scene_index=None, require_prompt=True, strict_prompt=False):
    errors = check_narration(scene.get("narration", ""), scene_index)
    prompt = (scene.get("prompt") or scene.get("visual_prompt") or "").strip()
    if require_prompt and not prompt:
        errors.append(ProductionGuardError(
            "La escena no tiene prompt visual [IMG:].",
            "Agrega [IMG: descripcion visual] al principio de la escena.",
            code="empty_prompt", scene_index=scene_index))
    if prompt and detect_json_leakage(prompt):
        errors.append(ProductionGuardError(
            "El prompt visual contiene codigo interno (JSON).",
            "Escribe el prompt como descripcion visual en texto normal.",
            code="json_in_prompt", scene_index=scene_index))
    if prompt and prompt_is_narration_copy(prompt, scene.get("narration", ""),
                                           strict=strict_prompt):
        errors.append(ProductionGuardError(
            "El prompt visual es una copia de la narracion; la imagen "
            "saldria describiendo texto, no una escena.",
            "Describe lo que se VE (personaje, lugar, accion, luz), no lo "
            "que se escucha.",
            code="prompt_equals_narration", scene_index=scene_index))
    if len(prompt) > MAX_PROMPT_CHARS:
        errors.append(ProductionGuardError(
            f"El prompt visual es demasiado largo ({len(prompt)} caracteres).",
            "Resumelo a una o dos frases visuales.",
            code="prompt_too_long", scene_index=scene_index))
    return errors


def check_scenes(scenes, require_prompt=True, strict_prompt=False):
    errors = []
    if not scenes:
        errors.append(ProductionGuardError(
            "El guion no tiene escenas.",
            "Pega el pack completo con al menos una escena [IMG:] + narracion.",
            code="no_scenes"))
        return errors
    for i, scene in enumerate(scenes):
        errors.extend(check_scene(scene, i, require_prompt, strict_prompt))
    return errors


def check_meta(meta):
    errors = []
    if not (meta or {}).get("title", "").strip():
        errors.append(ProductionGuardError(
            "El pack no tiene titulo.",
            "Agrega una linea 'Title: ...' al principio del pack.",
            code="empty_title"))
    for key in ("title", "thumbnail_text", "description", "tags"):
        value = (meta or {}).get(key, "") or ""
        if detect_json_leakage(value) or detect_img_leakage(value):
            errors.append(ProductionGuardError(
                f"El campo '{key}' contiene codigo interno o un prompt "
                "[IMG:] filtrado.",
                "Deja ese campo en texto normal, listo para publicar.",
                code="meta_leakage"))
    return errors


def check_pack(meta, scenes, mode="production", require_prompt=True):
    """Reporte sin lanzar: {ok, mode, errors:[dict]}. En diagnostico los
    errores se reportan igual (para verlos), pero validate_* no bloquea
    por placeholders/tonos; el JSON en narracion bloquea SIEMPRE."""
    errors = check_meta(meta) + check_scenes(scenes, require_prompt)
    return {"ok": not errors, "mode": mode,
            "errors": [e.to_dict() for e in errors]}


def _raise_if(errors):
    if errors:
        raise errors[0]


def validate_meta(meta):
    _raise_if(check_meta(meta))
    return meta


def validate_scenes(scenes, require_prompt=True, strict_prompt=False):
    _raise_if(check_scenes(scenes, require_prompt, strict_prompt))
    return scenes


def validate_pack(meta, scenes, mode="production", require_prompt=True):
    """Bloquea (lanza ProductionGuardError) si el pack no es producible.
    El JSON/[IMG:] en narracion bloquea tambien en diagnostico: eso no
    es una prueba valida de nada."""
    _raise_if(check_meta(meta) + check_scenes(scenes, require_prompt))
    return meta, scenes


def validate_subtitle_text(text):
    """Subtitulos: nunca JSON ni [IMG:] quemados en el video."""
    if detect_json_leakage(text) or detect_img_leakage(text):
        raise ProductionGuardError(
            "Los subtitulos contienen codigo interno o un prompt [IMG:].",
            "Regenera los subtitulos desde la narracion limpia de cada escena.",
            code="subtitle_leakage")
    return text


def check_asset_provenance(source, kind="image", mode="production"):
    """None si el asset puede usarse; ProductionGuardError si no.

    kind: 'image' | 'voice'. En produccion, placeholder y tono estan
    prohibidos. En diagnostico se permiten (etiquetados)."""
    src = (source or "").strip().lower()
    if mode == "diagnostic":
        return None
    if kind == "image" and src in PLACEHOLDER_SOURCES:
        return ProductionGuardError(
            "La imagen es un dibujo de respaldo (placeholder), no una "
            "imagen IA real. En produccion eso esta bloqueado.",
            "Abre OmniTube/ComfyUI para generar con tu FLUX local, o "
            "conecta un proveedor de imagenes, y reanuda: solo se "
            "regeneran las imagenes que faltan.",
            code="placeholder_in_production")
    if kind == "voice" and src in TONE_SOURCES:
        return ProductionGuardError(
            "La narracion es un tono de prueba, no una voz real. En "
            "produccion eso esta bloqueado.",
            "Revisa tu internet (voz edge-tts gratis) o elige otra voz "
            "real, y reanuda: solo se regenera la voz que falta.",
            code="tone_in_production")
    if not src:
        return ProductionGuardError(
            "No se sabe de donde salio este archivo (sin procedencia).",
            "Regenera esta pieza para que quede registrada su fuente real.",
            code="unknown_provenance")
    return None


def validate_asset_provenance(source, kind="image", mode="production"):
    err = check_asset_provenance(source, kind, mode)
    if err:
        raise err
    return source


# ---------- Guion estructurado (Ollama / modelos locales) ----------
def validate_structured_script(obj, mode="production"):
    """Valida {scenes:[{chapter,narration,visual_prompt,duration_s,
    transition,music}]} y devuelve escenas normalizadas:
    [{chapter, narration, prompt, visual_prompt, duration_s, transition,
      music}].

    Separacion estricta: narration = solo lo que se escucha;
    visual_prompt = solo lo que se ve. Copias entre ambos = rechazo.
    Lanza ProductionGuardError con el motivo en espanol."""
    if isinstance(obj, str):
        try:
            obj = json.loads(obj)
        except Exception:
            raise ProductionGuardError(
                "El modelo no devolvio un guion estructurado valido (no es JSON).",
                "Reintenta la generacion o pega un pack manual.",
                code="structured_not_json")
    if not isinstance(obj, dict) or not isinstance(obj.get("scenes"), list):
        raise ProductionGuardError(
            "El guion estructurado no trae la lista 'scenes'.",
            "Reintenta la generacion; si se repite, usa un pack manual.",
            code="structured_no_scenes")
    raw_scenes = obj["scenes"]
    if not raw_scenes:
        raise ProductionGuardError(
            "El guion estructurado llego sin escenas.",
            "Reintenta la generacion con un tema mas concreto.",
            code="structured_empty")
    scenes = []
    for i, raw in enumerate(raw_scenes):
        if not isinstance(raw, dict):
            raise ProductionGuardError(
                "Una escena del guion estructurado no es un objeto valido.",
                "Reintenta la generacion del guion.",
                code="structured_bad_scene", scene_index=i)
        narration = raw.get("narration")
        visual = raw.get("visual_prompt", raw.get("prompt"))
        if not isinstance(narration, str) or not narration.strip():
            raise ProductionGuardError(
                "La escena no trae narracion (texto para escuchar).",
                "Reintenta la generacion del guion.",
                code="structured_no_narration", scene_index=i)
        if not isinstance(visual, str) or not visual.strip():
            raise ProductionGuardError(
                "La escena no trae visual_prompt (descripcion de la imagen).",
                "Reintenta la generacion del guion.",
                code="structured_no_visual", scene_index=i)
        narration = " ".join(narration.split())
        visual = " ".join(visual.split())
        # Reusa las guardas de narracion/prompt con separacion estricta.
        _raise_if(check_scene({"narration": narration, "prompt": visual},
                              i, require_prompt=True, strict_prompt=True))
        duration = raw.get("duration_s")
        if duration is None:
            duration = round(max(2.0, len(narration.split()) / 2.5), 1)
        try:
            duration = float(duration)
        except (TypeError, ValueError):
            raise ProductionGuardError(
                "duration_s no es un numero.",
                "Reintenta la generacion del guion.",
                code="structured_bad_duration", scene_index=i)
        if not (1.0 <= duration <= 60.0):
            raise ProductionGuardError(
                f"duration_s={duration} esta fuera de rango (1-60 s por escena).",
                "Divide las escenas largas; cada una debe durar 6-10 s.",
                code="structured_bad_duration", scene_index=i)
        transition = raw.get("transition", "")
        music = raw.get("music", "")
        if not isinstance(transition, str) or not isinstance(music, str):
            raise ProductionGuardError(
                "transition/music deben ser texto.",
                "Reintenta la generacion del guion.",
                code="structured_bad_field", scene_index=i)
        scenes.append({
            "chapter": str(raw.get("chapter", "") or ""),
            "narration": narration,
            "prompt": visual,
            "visual_prompt": visual,
            "duration_s": duration,
            "transition": transition,
            "music": music,
        })
    return scenes
