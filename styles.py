"""Formatos y estilos de CreationTube (como OmniTube, pero tuyos).
Cada estilo ajusta: prompt de imagen, voz, ritmo, subtitulos y musica."""

FORMATS = {
    "long":  {"label": "Largo YouTube 16:9", "width": 1920, "height": 1080,
              "thumb": (1280, 720), "subtitle_size": 22},
    "short": {"label": "Short vertical 9:16", "width": 1080, "height": 1920,
              "thumb": (720, 1280), "subtitle_size": 30},
    "square": {"label": "Cuadrado 1:1", "width": 1080, "height": 1080,
               "thumb": (1080, 1080), "subtitle_size": 26},
}

STYLES = {
    "stickman": {
        "label": "Stickman Mr. Taro",
        "image_style": "clean flat stickman illustration, Mr. Taro character, bold shapes, high contrast, no text",
        "palette": [(18,24,48),(48,18,32),(16,42,36),(52,36,12)],
        "voice_rate": "+0%", "music_volume": 0.08, "zoom": 0.0008},
    "toll-tale-3d": {
        "label": "Pueblo 3D (tipo Toll Tale)",
        "image_style": "cute 3d render, tiny clay village, soft light, Mr. Taro character, cinematic, no text",
        "palette": [(24,40,64),(64,40,24),(28,56,40),(56,28,64)],
        "voice_rate": "+0%", "music_volume": 0.08, "zoom": 0.0006},
    "documentary": {
        "label": "Documental cinematografico",
        "image_style": "cinematic documentary still, dramatic natural light, photorealistic, epic scale, no text",
        "palette": [(12,18,28),(28,22,14),(14,30,34),(34,16,16)],
        "voice_rate": "-5%", "music_volume": 0.10, "zoom": 0.0005},
    "horror": {
        "label": "Terror / misterio oscuro",
        "image_style": "dark horror illustration, fog, deep shadows, eerie glow, cinematic, no text",
        "palette": [(8,8,14),(20,8,12),(8,16,12),(16,12,24)],
        "voice_rate": "-10%", "music_volume": 0.12, "zoom": 0.0004},
    "explainer": {
        "label": "Explicativo / pizarra",
        "image_style": "clean educational flat illustration, simple icons, bright background, clear composition, no text",
        "palette": [(20,44,72),(72,52,20),(20,64,52),(60,28,72)],
        "voice_rate": "+5%", "music_volume": 0.06, "zoom": 0.0008},
    "kids": {
        "label": "Infantil colorido",
        "image_style": "colorful kids cartoon, rounded shapes, cheerful, soft pastel background, no text",
        "palette": [(64,36,84),(36,72,84),(84,52,36),(44,84,52)],
        "voice_rate": "+0%", "music_volume": 0.10, "zoom": 0.0010},
    "anime": {
        "label": "Anime",
        "image_style": "anime illustration, vibrant colors, detailed background, dramatic sky, no text",
        "palette": [(28,24,72),(72,28,52),(24,60,72),(72,56,24)],
        "voice_rate": "+0%", "music_volume": 0.09, "zoom": 0.0007},
    "realistic": {
        "label": "Realista / foto",
        "image_style": "photorealistic, natural light, shallow depth of field, editorial photography, no text",
        "palette": [(30,34,40),(44,38,30),(30,44,40),(40,30,36)],
        "voice_rate": "+0%", "music_volume": 0.07, "zoom": 0.0005},
    "retro": {
        "label": "Retro / historia antigua",
        "image_style": "vintage illustration, aged paper texture, sepia tones, engraving style, no text",
        "palette": [(52,40,24),(44,32,20),(56,44,28),(40,36,24)],
        "voice_rate": "-5%", "music_volume": 0.08, "zoom": 0.0005},
    "space": {
        "label": "Espacio / ciencia",
        "image_style": "space documentary still, nebula, stars, cinematic scale, photorealistic, no text",
        "palette": [(10,12,36),(24,12,44),(10,28,40),(36,16,28)],
        "voice_rate": "-5%", "music_volume": 0.10, "zoom": 0.0005},
}

def apply_preset(cfg, fmt="long", style="stickman"):
    f = FORMATS.get(fmt, FORMATS["long"])
    s = STYLES.get(style, STYLES["stickman"])
    cfg = dict(cfg)
    cfg.update({"width": f["width"], "height": f["height"],
                "thumb_size": f["thumb"], "subtitle_size": f["subtitle_size"],
                "image_style": s["image_style"], "palette": s["palette"],
                "voice_rate": s["voice_rate"], "music_volume": s["music_volume"],
                "zoom": s["zoom"], "format": fmt, "style": style})
    return cfg
