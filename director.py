#!/usr/bin/env python3
"""CreatorTube Fase 2 - AI Video Director + Smart Prompt Engine.

Analiza cada escena (narracion + prompt original) y decide el formato
visual que mejor la explica, construye un prompt inteligente con objeto,
materiales, entorno, composicion, luz y restricciones fisicas, y aplica
consistencia visual entre escenas (ancla de identidad + semilla base).

Regla de oro: la paleta del canal NUNCA tiñe los colores naturales de
los objetos (el caucho es negro, no turquesa). La paleta solo puede
vivir en fondos, luz ambiental y acentos graficos.
"""
import hashlib
import re

FORMATS = {
    "foto_realista": "photorealistic photography",
    "corte_transversal": "technical cutaway cross-section visualization",
    "componentes_desmontados": "exploded view of components, engineering visualization",
    "diagrama_tecnico": "clean technical diagram style illustration",
    "motion_graphics": "motion graphics style frame, clean shapes and data",
    "clip_cinematografico": "cinematic film still",
    "animacion_2d": "flat 2D animated explainer frame",
    "animacion_3d": "high quality 3D render, physically based materials",
    "macro_cientifico": "extreme macro scientific photography",
}

_RULES = [
    (r"cross[- ]?section|cutaway|corte transversal|inside|interior|por dentro",
     "corte_transversal"),
    (r"exploded|desmontad|components|componentes|parts of|piezas",
     "componentes_desmontados"),
    (r"\b(diagram|blueprint|diagrama|schematic|chart)\b|plano tecnico",
     "diagrama_tecnico"),
    (r"macro|microscop|tiny|extreme close|detalle|hairs|pelos",
     "macro_cientifico"),
    (r"3d render|render style|modelado",
     "animacion_3d"),
    (r"factory|industrial|mold|molde|machine|maquina|engine|motor",
     "clip_cinematografico"),
    (r"\b(map|atlas|mapa)\b|geograph",
     "motion_graphics"),
]

_NATURAL_COLORS = (
    "natural true-to-life colors of every object and material, "
    "black rubber stays black, metal stays metallic gray, "
    "skin and materials keep their real color, "
    "channel palette only in background and ambient light, "
    "never tint the main object"
)
_PHYSICS = (
    "physically plausible geometry and proportions, correct materials, "
    "no deformed objects, no extra limbs or parts, no text, no watermark, "
    "no letters or numbers in the image"
)


def classify(scene):
    """Decide el formato visual de una escena."""
    text = (scene.get("prompt", "") + " " + scene.get("narration", "")).lower()
    for pattern, fmt in _RULES:
        if re.search(pattern, text):
            return fmt
    return "foto_realista"


def identity_anchor(scenes):
    """Ancla de consistencia: objeto principal comun del proyecto."""
    words = {}
    for s in scenes:
        for w in re.findall(r"[a-z]{4,}", (s.get("prompt", "")).lower()):
            words[w] = words.get(w, 0) + 1
    common = [w for w, c in sorted(words.items(), key=lambda kv: -kv[1])
              if c >= max(2, len(scenes) // 3)][:4]
    return "consistent main subject across all scenes: " + ", ".join(common) \
        if common else "consistent visual identity across all scenes"


def base_seed(project_title):
    return int(hashlib.sha256(project_title.encode()).hexdigest()[:6], 16) % 100000


def smart_prompt(scene, fmt=None, anchor=""):
    """Prompt inteligente: formato + objeto/accion original + materiales
    y colores naturales + composicion + luz + restricciones fisicas."""
    fmt = fmt or classify(scene)
    original = scene.get("prompt", "").strip().rstrip(",")
    # Quitar instrucciones de paleta que tiñen el objeto (causa de los
    # hilos turquesa de la escena 2): la paleta va solo al fondo.
    original = re.sub(r"(turquoise|teal|cyan|navy|amber) (accents|lines|light|background|glow)",
                      "neutral background", original, flags=re.I)
    parts = [
        FORMATS[fmt],
        original,
        "clear main subject, realistic materials and textures",
        "balanced composition, subject in focus, depth of field",
        "cinematic natural lighting",
        _NATURAL_COLORS,
        _PHYSICS,
    ]
    if anchor:
        parts.append(anchor)
    return ", ".join(p for p in parts if p)


def storyboard(scenes, project_title=""):
    """Storyboard dirigido: formato, prompt inteligente y semilla por escena."""
    anchor = identity_anchor(scenes)
    seed0 = base_seed(project_title or "creatortube")
    board = []
    for i, scene in enumerate(scenes):
        fmt = classify(scene)
        board.append({
            "index": i,
            "format": fmt,
            "format_label": FORMATS[fmt],
            "prompt": smart_prompt(scene, fmt, anchor),
            "seed": seed0 + i,
            "narration": scene.get("narration", ""),
        })
    return {"anchor": anchor, "scenes": board}
