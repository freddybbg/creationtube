#!/usr/bin/env python3
"""CreatorTube - Ollama local: guiones estructurados validados (Fase 1, WS-B).

Ollama corre en la PC de Freddy (127.0.0.1:11434) y es gratis. El modelo
NUNCA se asume: se lista lo instalado (/api/tags) y se usa el configurado
o el primero instalado. Nada de hardcodear "llama3.1" como si existiera.

El guion se pide como JSON estricto y se valida ANTES de convertirlo a
pack: si el modelo devuelve JSON roto, narracion con JSON/[IMG:] dentro
o escenas gigantes, se reintenta con el error como retroalimentacion
(maximo 2 reintentos) y si sigue mal, se lanza un error en espanol.
El JSON crudo jamas llega a la narracion ni a los subtitulos.

Validacion: si guards.py (WS-A) esta presente se usa
guards.validate_structured_script; si no, la validacion local de este
modulo aplica las mismas reglas basicas. Dependencia documentada en
WS-B-NOTES.md.
"""
import json
import re
import urllib.error
import urllib.request

DEFAULT_URL = "http://127.0.0.1:11434"
MAX_NARRATION_WORDS = 120   # mismo limite anti-basura del pipeline actual
MIN_NARRATION_WORDS = 4
WORDS_PER_MINUTE = 150


class OllamaError(RuntimeError):
    """Error de Ollama/guion con mensaje en espanol claro para Freddy."""


def _base(cfg):
    cfg = cfg or {}
    return str(cfg.get("ollama_url") or DEFAULT_URL).rstrip("/")


def _get_json(url, timeout=3):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _post_json(url, body, timeout=900):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


# ------------------------------------------------------------ deteccion

def list_models(cfg=None, timeout=3):
    """Modelos instalados segun /api/tags. Nunca lanza."""
    base = _base(cfg)
    try:
        tags = _get_json(base + "/api/tags", timeout=timeout)
    except Exception as e:
        return {"state": "missing", "url": base, "version": None,
                "models": [],
                "error_es": "Ollama no responde. Instalalo desde ollama.com "
                            "y dejalo corriendo, o sigue con packs de Milo. "
                            f"Detalle: {type(e).__name__}: {e}"}
    models = []
    for m in tags.get("models", []):
        models.append({"name": m.get("name", "?"),
                       "size_bytes": m.get("size"),
                       "modified_at": m.get("modified_at", ""),
                       "details": m.get("details", {})})
    state = "connected" if models else "configuration_required"
    return {"state": state, "url": base, "version": None, "models": models,
            "error_es": "" if models else
            "Ollama esta instalado pero sin modelos: descarga uno, por "
            "ejemplo 'ollama pull llama3.1' en una terminal."}


def test_connection(cfg=None, timeout=3):
    """Prueba de conexion sin generar texto: /api/version + /api/tags."""
    base = _base(cfg)
    result = list_models(cfg, timeout=timeout)
    if result["state"] == "missing":
        return result
    try:
        version = _get_json(base + "/api/version", timeout=timeout)
        result["version"] = version.get("version")
    except Exception:
        result["version"] = None  # tags respondio: hay conexion igual
    return result


# alias con el nombre que usa el contrato de la API
detect = test_connection


def select_model(cfg=None, available=None):
    """Modelo a usar: el configurado si esta instalado; si no, el primero.

    Lanza OllamaError en espanol si no hay modelos o si el configurado
    no esta instalado (mejor decirlo que fallar a mitad del guion).
    """
    cfg = cfg or {}
    if available is None:
        info = list_models(cfg)
        if info["state"] == "missing":
            raise OllamaError(info["error_es"])
        available = [m["name"] for m in info["models"]]
    else:
        available = [m["name"] if isinstance(m, dict) else str(m)
                     for m in available]
    if not available:
        raise OllamaError(
            "Ollama no tiene ningun modelo instalado. Descarga uno, por "
            "ejemplo 'ollama pull llama3.1', y reintenta.")
    wanted = str(cfg.get("ollama_model") or "").strip()
    if wanted:
        if wanted in available:
            return wanted
        # Ollama a veces reporta "modelo:latest" y la config trae "modelo"
        for name in available:
            if name.split(":")[0] == wanted.split(":")[0]:
                return name
        raise OllamaError(
            f"El modelo configurado '{wanted}' no esta instalado en Ollama. "
            f"Instalados: {', '.join(available)}. Cambia ollama_model en "
            f"config.json o descargalo con 'ollama pull {wanted}'.")
    return available[0]


# ------------------------------------------------------------ validacion

_LEAK_PATTERNS = [
    (re.compile(r"\[IMG\s*:", re.I), "contiene [IMG:] dentro de la narracion"),
    (re.compile(r"\{\s*\""), "contiene JSON crudo"),
    (re.compile(r"\"(narration|visual_prompt|chapters|scenes)\"\s*:"),
     "contiene claves JSON del esquema"),
    (re.compile(r"```"), "contiene bloques de codigo"),
    (re.compile(r"\{\{[A-Z]+\}\}"), "contiene un placeholder sin sustituir"),
]


def _local_validate(data, target_words=None):
    """Reglas locales (mismas que debe aplicar guards.py). Lista de errores."""
    errors = []
    if not isinstance(data, dict):
        return ["la respuesta no es un objeto JSON"]
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append("falta 'title' (texto no vacio)")
    chapters = data.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        return errors + ["falta 'chapters' (lista con al menos 1 capitulo)"]
    total_words = 0
    total_scenes = 0
    for ci, chapter in enumerate(chapters, 1):
        if not isinstance(chapter, dict):
            errors.append(f"capitulo {ci} no es un objeto")
            continue
        if not str(chapter.get("name", "")).strip():
            errors.append(f"capitulo {ci} sin 'name'")
        scenes = chapter.get("scenes")
        if not isinstance(scenes, list) or not scenes:
            errors.append(f"capitulo {ci} sin 'scenes'")
            continue
        for si, scene in enumerate(scenes, 1):
            total_scenes += 1
            where = f"capitulo {ci} escena {si}"
            if not isinstance(scene, dict):
                errors.append(f"{where} no es un objeto")
                continue
            narration = scene.get("narration")
            if not isinstance(narration, str) or not narration.strip():
                errors.append(f"{where} sin 'narration'")
                continue
            words = len(narration.split())
            total_words += words
            if words < MIN_NARRATION_WORDS:
                errors.append(f"{where}: narracion demasiado corta "
                              f"({words} palabras)")
            if words > MAX_NARRATION_WORDS:
                errors.append(f"{where}: narracion de {words} palabras "
                              f"(maximo {MAX_NARRATION_WORDS} por escena; "
                              "parece texto pegado o JSON filtrado)")
            for pattern, why in _LEAK_PATTERNS:
                if pattern.search(narration):
                    errors.append(f"{where}: la narracion {why}")
                    break
            visual = scene.get("visual_prompt")
            if not isinstance(visual, str) or not visual.strip():
                errors.append(f"{where} sin 'visual_prompt'")
            elif "[IMG" in visual.upper() or "{" in visual:
                errors.append(f"{where}: visual_prompt con formato invalido")
            duration = scene.get("duration_s")
            if duration is not None:
                if not isinstance(duration, (int, float)) \
                        or not (2 <= duration <= 30):
                    errors.append(f"{where}: duration_s fuera de rango "
                                  f"({duration!r}, esperado 2-30)")
            for key in ("transition", "music"):
                if key in scene and not isinstance(scene[key], str):
                    errors.append(f"{where}: '{key}' debe ser texto")
    if total_scenes == 0:
        errors.append("el guion no tiene ninguna escena")
    if target_words and total_words:
        ratio = total_words / float(target_words)
        if ratio < 0.55 or ratio > 1.5:
            errors.append(
                f"duracion fuera de objetivo: {total_words} palabras de "
                f"narracion, objetivo ~{target_words} "
                f"({ratio:.0%} del objetivo)")
    return errors


def validate_structured(data, target_words=None):
    """Valida con guards.py si existe; si no, con las reglas locales.

    Devuelve lista de errores (vacia = valido). Acepta los formatos de
    retorno razonables de guards.validate_structured_script sin asumir
    uno concreto, porque WS-A lo escribe en paralelo.
    """
    local_errors = _local_validate(data, target_words=target_words)
    try:
        import guards  # WS-A; puede no existir todavia
        fn = getattr(guards, "validate_structured_script", None)
    except Exception:
        fn = None
    if fn is None:
        return local_errors
    # guards.py (WS-A) valida el esquema plano {scenes:[{chapter,...}]}
    # y devuelve las escenas normalizadas, o lanza ProductionGuardError.
    # Aqui el esquema del modelo es {title, chapters:[{name, scenes}]},
    # asi que se aplana antes de llamar, sin perder el capitulo.
    flat = {"title": data.get("title", "") if isinstance(data, dict) else "",
            "scenes": []}
    if isinstance(data, dict):
        for chapter in data.get("chapters", []) or []:
            if not isinstance(chapter, dict):
                continue
            for scene in chapter.get("scenes", []) or []:
                if isinstance(scene, dict):
                    flat["scenes"].append(
                        {"chapter": chapter.get("name", ""), **scene})
    try:
        result = fn(flat)
    except Exception as e:
        return local_errors + [str(e)]
    guard_errors = []
    if result is None or result is True:
        guard_errors = []
    elif result is False:
        guard_errors = ["guards.py rechazo el guion sin detalle"]
    elif isinstance(result, (list, tuple)):
        if len(result) == 2 and isinstance(result[0], bool):
            ok, errs = result
            guard_errors = [] if ok else [str(x) for x in (errs or [])] \
                or ["guards.py rechazo el guion sin detalle"]
        elif all(isinstance(x, dict) and "narration" in x for x in result):
            guard_errors = []  # escenas normalizadas = valido
        else:
            guard_errors = [str(x) for x in result]
    elif isinstance(result, dict):
        if result.get("valid") is False or result.get("ok") is False:
            guard_errors = [str(x) for x in result.get("errors", [])] \
                or ["guards.py rechazo el guion sin detalle"]
        elif result.get("errors"):
            guard_errors = [str(x) for x in result["errors"]]
    # Union sin duplicados, orden estable. Las reglas locales de fuga de
    # JSON se aplican siempre: son la linea que protege la narracion.
    seen, merged = set(), []
    for err in local_errors + guard_errors:
        if err not in seen:
            seen.add(err)
            merged.append(err)
    return merged


def extract_json(text):
    """Extrae el objeto JSON de la respuesta del modelo. None si no hay."""
    if not isinstance(text, str):
        return None
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(cleaned[start:end + 1])
    except Exception:
        return None


def to_pack_text(structured):
    """Convierte el guion validado al formato pack del pipeline.

    Title: ... / # Capitulo / [IMG: prompt visual] Narracion
    """
    lines = [f"Title: {structured['title'].strip()}", ""]
    for chapter in structured["chapters"]:
        lines.append(f"# {str(chapter['name']).strip()}")
        for scene in chapter["scenes"]:
            visual = " ".join(str(scene["visual_prompt"]).split())
            narration = " ".join(str(scene["narration"]).split())
            lines.append(f"[IMG: {visual}] {narration}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


script_to_pack = to_pack_text


# ------------------------------------------------------------ generacion

def _build_prompt(title, language, minutes, target_words, scene_count,
                  style_hint, character):
    char_note = f" Recurring character in every visual_prompt: {character}." \
        if character else ""
    style_note = f" Visual style: {style_hint}." if style_hint else ""
    return f"""Write an ORIGINAL faceless YouTube script.
Title: {title}
Language of narration and chapter names: {language}
Total narration: about {target_words} words ({minutes} minutes spoken).
Structure: 3-6 chapters, about {scene_count} scenes total. Each scene is
6-10 seconds of narration (15-30 words). Strong hook in the first scene.
Facts must be real; if unsure, say less rather than invent numbers.
Do not copy any existing video.{char_note}{style_note}
visual_prompt: one concrete image description per scene, in English,
no text or words inside the image.

Reply with ONLY a valid JSON object, no markdown, no explanation, exactly
this shape:
{{"title": "...", "chapters": [{{"name": "...", "scenes": [
{{"narration": "...", "visual_prompt": "...", "duration_s": 8,
"transition": "cut", "music": "calm"}}]}}]}}
The narration must be plain spoken text only: never JSON, never [IMG:],
never instructions."""


def generate_script(cfg, title, language="en", minutes=10, model=None,
                    style_hint="", character="", max_retries=2,
                    timeout=None):
    """Guion estructurado con Ollama, validado, listo para el pipeline.

    Devuelve {pack_text, structured, model, attempts, words}.
    Lanza OllamaError en espanol si Ollama no esta, no hay modelo, o el
    modelo no entrega un guion valido tras los reintentos.
    """
    cfg = cfg or {}
    if not str(title or "").strip():
        raise OllamaError("Falta el titulo/tema del video para pedir el guion.")
    info = list_models(cfg)
    if info["state"] == "missing":
        raise OllamaError(info["error_es"])
    available = [m["name"] for m in info["models"]]
    chosen = model or select_model(cfg, available=available)
    if chosen not in available:
        chosen = select_model(dict(cfg, ollama_model=chosen),
                              available=available)
    minutes = max(1, float(minutes))
    target_words = int(minutes * WORDS_PER_MINUTE)
    scene_count = max(6, int(minutes * 60 / 8))
    temperature = cfg.get("ollama_temperature", 0.7)
    try:
        temperature = min(1.5, max(0.0, float(temperature)))
    except Exception:
        temperature = 0.7
    options = {"temperature": temperature}
    if cfg.get("ollama_num_ctx"):
        try:
            options["num_ctx"] = int(cfg["ollama_num_ctx"])
        except Exception:
            pass
    gen_timeout = timeout or cfg.get("ollama_timeout_s") or 900

    prompt = _build_prompt(title, language, minutes, target_words,
                           scene_count, style_hint, character)
    attempts_allowed = max(0, int(max_retries)) + 1
    last_errors = []
    for attempt in range(1, attempts_allowed + 1):
        full_prompt = prompt
        if last_errors:
            full_prompt += (
                "\n\nYour previous answer was REJECTED for these reasons:\n- "
                + "\n- ".join(last_errors[:8])
                + "\nFix every problem and reply again with ONLY the "
                  "corrected JSON object.")
        body = {"model": chosen, "prompt": full_prompt, "stream": False,
                "format": "json", "options": options}
        try:
            out = _post_json(_base(cfg) + "/api/generate", body,
                             timeout=gen_timeout)
        except urllib.error.HTTPError as e:
            raise OllamaError(
                f"Ollama rechazo la peticion (HTTP {e.code}). Revisa que el "
                f"modelo '{chosen}' este descargado: ollama list")
        except Exception as e:
            raise OllamaError(
                "No pude hablar con Ollama generando el guion. Revisa que "
                f"siga corriendo. Detalle: {type(e).__name__}: {e}")
        raw = out.get("response", "") if isinstance(out, dict) else ""
        data = extract_json(raw)
        if data is None:
            last_errors = ["la respuesta no contenia un objeto JSON valido"]
            continue
        errors = validate_structured(data, target_words=target_words)
        if errors:
            last_errors = errors
            continue
        words = sum(len(s["narration"].split())
                    for ch in data["chapters"] for s in ch["scenes"])
        return {"pack_text": to_pack_text(data), "structured": data,
                "model": chosen, "attempts": attempt, "words": words,
                "target_words": target_words}
    raise OllamaError(
        f"El modelo local '{chosen}' no entrego un guion valido tras "
        f"{attempts_allowed} intentos. Ultimos problemas: "
        + "; ".join(last_errors[:5])
        + ". Prueba un modelo mas capaz o pide el pack a Milo. "
          "No se guardo ningun guion a medias.")
