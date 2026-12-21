"""Fase B: contrato de motores de escena.
Entrada: escena dict(id, engine, duration_s, prompt/script, params, seed)
Salida: scenes/<id>.mp4 (1920x1080 o 1080x1920, 30fps) + <id>.json QC.
Motores: still (FLUX+camara), diagram (codigo), blender (Fase D),
clip (Wan, Fase F), stock (licencia registrada)."""
import json
from pathlib import Path

ENGINES = ("still", "diagram", "blender", "clip", "stock")
PENDING_PHASE = {"blender": "D", "clip": "F"}

def validate(scene):
    if scene.get("engine") not in ENGINES:
        raise ValueError(f"Motor desconocido: {scene.get('engine')}")
    if scene["engine"] in PENDING_PHASE:
        raise ValueError(f"Motor {scene['engine']} llega en la Fase {PENDING_PHASE[scene['engine']]}")
    return True

def render_diagram(scene, out_dir, size=(1920, 1080)):
    """Diagrama por codigo: flechas y etiquetas exactas, sin errores de IA."""
    from PIL import Image, ImageDraw, ImageFont
    validate({**scene, "engine": "diagram"})
    img = Image.new("RGB", size, (16, 26, 49))
    d = ImageDraw.Draw(img)
    try: font = ImageFont.truetype("arial.ttf", 44)
    except Exception: font = ImageFont.load_default()
    steps = (scene.get("params") or {}).get("steps") or [scene.get("script", "")]
    n = max(len(steps), 1); w = size[0] // n
    for i, label in enumerate(steps):
        x = i * w + 30; y = size[1] // 2 - 90
        d.rounded_rectangle([x, y, x + w - 60, y + 180], 28,
                            fill=(22, 38, 68), outline=(0, 221, 224), width=3)
        d.text((x + 24, y + 60), str(label)[:28], fill=(247, 248, 250), font=font)
        if i < n - 1:
            d.line([x + w - 55, y + 90, x + w - 5, y + 90], fill=(255, 176, 0), width=6)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    png = out / f"{scene['id']}.png"; img.save(png)
    meta = {"id": scene["id"], "engine": "diagram", "image": str(png),
            "duration_s": scene.get("duration_s"), "qc": "pending"}
    (out / f"{scene['id']}.json").write_text(json.dumps(meta, indent=2))
    return meta
