"""Formatos y estilos de CreatorTube (Fase 1: 22 estilos de Freddy).

Cada estilo ajusta de verdad la generacion de hoy: plantilla de prompt de
imagen, composicion, luz, paleta, personaje, movimiento de camara (zoom
Ken Burns), ritmo de narracion (voice_rate), musica y subtitulos.

status:
- "functional": el prompt/ajustes cambian la imagen generada hoy mismo.
- "pending": la tecnica completa (animacion cuadro a cuadro / motion
  graphics animado) necesita un flujo que aun no tenemos; el preset de
  imagen fija + Ken Burns si se puede usar, y reason_es lo dice claro.

Los 10 ids historicos (stickman, documentary, ...) siguen funcionando
igual: son alias de los estilos nuevos y conservan sus valores exactos.
"""

FORMATS = {
    "long":  {"label": "Largo YouTube 16:9", "width": 1920, "height": 1080,
              "thumb": (1280, 720), "subtitle_size": 22},
    "short": {"label": "Short vertical 9:16", "width": 1080, "height": 1920,
              "thumb": (720, 1280), "subtitle_size": 30},
    "square": {"label": "Cuadrado 1:1", "width": 1080, "height": 1080,
               "thumb": (1080, 1080), "subtitle_size": 26},
}


def _sub(size=22, color="#FFFFFF", outline="#000000", margin=36):
    return {"font_size": size, "primary_color": color,
            "outline_color": outline, "outline": 2, "border_style": 1,
            "alignment": 2, "margin_v": margin, "font_name": ""}


def _style(style_id, label_es, label_en, image_style, palette, voice_rate,
           music_volume, zoom, composition, lighting, palette_es,
           character_notes, camera_movement, narrative_rhythm, transitions,
           subtitle_style=None, status="functional", reason_es="",
           extra=None):
    style = {
        "id": style_id,
        "label": label_es,               # compatibilidad historica
        "label_es": label_es,
        "label_en": label_en,
        "status": status,
        "reason_es": reason_es,
        "image_style": image_style,      # compatibilidad historica
        "image_prompt_template": "{prompt}, " + image_style,
        "composition": composition,
        "lighting": lighting,
        "palette": palette,              # compatibilidad (placeholder diag.)
        "palette_es": palette_es,
        "character_notes": character_notes,
        "camera_movement": camera_movement,
        "narrative_rhythm": narrative_rhythm,
        "transitions": transitions,
        "voice_rate": voice_rate,
        "music_volume": music_volume,
        "zoom": zoom,
        "subtitle_style": subtitle_style or _sub(),
    }
    if extra:
        style.update(extra)
    return style


# Los 22 estilos pedidos por Freddy, en su orden.
_FREDDY = [
    _style("cinematic-documentary", "Documental cinematografico",
           "Cinematic Documentary",
           "cinematic documentary still, dramatic natural light, photorealistic, epic scale, no text",
           [(12, 18, 28), (28, 22, 14), (14, 30, 34), (34, 16, 16)],
           "-5%", 0.10, 0.0005,
           "Plano amplio con sujeto descentrado, profundidad de campo",
           "Luz natural dramatica, hora dorada o contraluz",
           "Azules profundos, dorados calidos, sombras ricas",
           "Personas reales o figura solitaria a escala epica",
           "Zoom lento y constante (Ken Burns suave)",
           "Pausado, solemne, frases con respiro",
           "Fundidos lentos entre capitulos"),
    _style("stickman-storytelling", "Stickman Mr. Taro (historias)",
           "Stickman Storytelling",
           "clean flat stickman illustration, Mr. Taro character, bold shapes, high contrast, no text",
           [(18, 24, 48), (48, 18, 32), (16, 42, 36), (52, 36, 12)],
           "+0%", 0.08, 0.0008,
           "Mr. Taro centrado, fondo plano de un solo color, un objeto clave grande",
           "Plana, sin sombras, alto contraste",
           "Fondos oscuros saturados, personaje blanco, acento amarillo",
           "Mr. Taro siempre igual: cabeza redonda, cuerpo de palitos, expresivo",
           "Zoom medio hacia el personaje",
           "Directo y conversacional, gancho rapido",
           "Corte directo por escena"),
    _style("stick-figure-animation", "Animacion de palitos",
           "Stick Figure Animation",
           "stick figure animation frame, hand-drawn black stick character on white background, motion lines, expressive pose, no text",
           [(240, 240, 240), (220, 225, 235), (235, 230, 220), (225, 235, 228)],
           "+5%", 0.06, 0.0010,
           "Personaje de palitos negro sobre fondo blanco, pose de accion clara",
           "Plana tipo pizarra blanca",
           "Blanco, negro y un color de acento",
           "Palitos clasico, gestos exagerados",
           "Zoom rapido con energia",
           "Rapido, comico, remates cortos",
           "Cortes secos tipo animacion",
           status="pending",
           reason_es="La animacion cuadro a cuadro de palitos necesita un "
                     "flujo de animacion que aun no tenemos; hoy funciona "
                     "como imagen fija estilo palitos + zoom Ken Burns."),
    _style("realistic-photography", "Fotografia realista",
           "Realistic Photography",
           "photorealistic, natural light, shallow depth of field, editorial photography, no text",
           [(30, 34, 40), (44, 38, 30), (30, 44, 40), (40, 30, 36)],
           "+0%", 0.07, 0.0005,
           "Foto editorial, sujeto en tercio, fondo desenfocado",
           "Luz natural suave de ventana",
           "Tonos naturales, piel realista",
           "Personas reales, sin personaje fijo",
           "Zoom muy lento, casi foto viva",
           "Natural, de reportaje",
           "Fundido suave"),
    _style("2d-cartoon", "Caricatura 2D", "2D Cartoon",
           "colorful 2d cartoon, bold outlines, rounded shapes, cheerful flat colors, no text",
           [(64, 36, 84), (36, 72, 84), (84, 52, 36), (44, 84, 52)],
           "+0%", 0.10, 0.0010,
           "Personaje grande y expresivo, fondo simple y colorido",
           "Plana y alegre, colores pastel",
           "Pasteles vivos, contornos gruesos",
           "Personaje caricatura consistente, ojos grandes",
           "Zoom alegre hacia la accion",
           "Ligero y divertido",
           "Corte directo con energia"),
    _style("3d-cartoon", "Caricatura 3D / Pueblo 3D", "3D Cartoon",
           "cute 3d render, tiny clay village, soft light, Mr. Taro character, cinematic, no text",
           [(24, 40, 64), (64, 40, 24), (28, 56, 40), (56, 28, 64)],
           "+0%", 0.08, 0.0006,
           "Miniatura 3D tipo diorama, personaje pequeno en un pueblo de arcilla",
           "Luz suave de estudio, sombras redondeadas",
           "Colores dulces de arcilla",
           "Mr. Taro version 3D arcilla, siempre el mismo",
           "Zoom lento de diorama",
           "Tierno y narrativo, tipo cuento",
           "Fundido suave"),
    _style("anime", "Anime", "Anime",
           "anime illustration, vibrant colors, detailed background, dramatic sky, no text",
           [(28, 24, 72), (72, 28, 52), (24, 60, 72), (72, 56, 24)],
           "+0%", 0.09, 0.0007,
           "Personaje anime con cielo dramatico y fondo detallado",
           "Luz de atardecer anime, brillos marcados",
           "Vibrante: azules, rosas, dorados",
           "Personaje anime consistente, ojos expresivos",
           "Zoom dramatico medio",
           "Emotivo, con pausas de impacto",
           "Corte con destello suave"),
    _style("whiteboard", "Pizarra blanca", "Whiteboard",
           "whiteboard explainer drawing, black marker line art on clean white board, simple icons and arrows, hand-drawn, no text",
           [(245, 245, 245), (235, 240, 245), (245, 240, 235), (238, 245, 238)],
           "+5%", 0.05, 0.0006,
           "Dibujo de marcador negro sobre pizarra blanca, iconos y flechas simples",
           "Plana, fondo blanco limpio",
           "Blanco, negro y azul de marcador",
           "Sin personaje fijo; iconos dibujados a mano",
           "Zoom suave de lectura",
           "Didactico, paso a paso",
           "Corte por idea",
           subtitle_style=_sub(color="#FFFFFF", outline="#000000")),
    _style("motion-graphics", "Graficos en movimiento", "Motion Graphics",
           "flat vector motion graphics still, geometric shapes, bold gradient background, clean infographic composition, no text",
           [(16, 24, 64), (64, 20, 80), (12, 60, 72), (72, 40, 16)],
           "+5%", 0.09, 0.0009,
           "Formas geometricas planas sobre degradado, composicion de infografia",
           "Plana digital, brillo neon suave",
           "Degradados azul-violeta-cian",
           "Sin personaje; formas e iconos vectoriales",
           "Zoom con energia digital",
           "Rapido, moderno, de red social",
           "Cortes al ritmo",
           status="pending",
           reason_es="Los elementos animados de motion graphics necesitan "
                     "un flujo de animacion que aun no tenemos; hoy "
                     "funciona como imagen vectorial fija + zoom Ken Burns."),
    _style("historical-documentary", "Documental historico",
           "Historical Documentary",
           "vintage illustration, aged paper texture, sepia tones, engraving style, historical scene, no text",
           [(52, 40, 24), (44, 32, 20), (56, 44, 28), (40, 36, 24)],
           "-5%", 0.08, 0.0005,
           "Escena historica amplia, textura de grabado antiguo",
           "Sepia, luz de epoca, papel envejecido",
           "Sepias, ocres, marrones",
           "Figuras de epoca, vestuario historico fiel",
           "Zoom lento y solemne",
           "Pausado, de archivo historico",
           "Fundido lento"),
    _style("financial-documentary", "Documental financiero",
           "Financial Documentary",
           "financial documentary still, dramatic city skyline and bank architecture, moody light, photorealistic, charts as abstract shapes without numbers, no text",
           [(14, 22, 40), (20, 36, 28), (40, 30, 14), (24, 16, 36)],
           "-5%", 0.09, 0.0005,
           "Arquitectura bancaria o skyline con escala de poder, sin numeros legibles",
           "Luz dramatica urbana, amanecer o anochecer",
           "Azul corporativo, dorado, verde dinero sobrio",
           "Sin personaje fijo; edificios, monedas, graficas abstractas",
           "Zoom lento de documental de negocios",
           "Serio, con datos y tension",
           "Fundido sobrio"),
    _style("scientific-documentary", "Documental cientifico",
           "Scientific Documentary",
           "scientific documentary still, laboratory and nature detail, macro photography, precise light, photorealistic, no text",
           [(12, 30, 40), (16, 40, 32), (28, 24, 48), (40, 36, 20)],
           "-5%", 0.08, 0.0005,
           "Detalle macro o laboratorio, sujeto cientifico claro",
           "Luz precisa de laboratorio o natural limpia",
           "Azules frios, verdes, blancos limpios",
           "Sin personaje fijo; especimenes, instrumentos, fenomenos",
           "Zoom lento de observacion",
           "Claro, curioso, paso a paso",
           "Fundido limpio"),
    _style("horror-stories", "Historias de terror", "Horror Stories",
           "dark horror illustration, fog, deep shadows, eerie glow, cinematic, no text",
           [(8, 8, 14), (20, 8, 12), (8, 16, 12), (16, 12, 24)],
           "-10%", 0.12, 0.0004,
           "Figura o lugar amenazante entre niebla, mucho espacio oscuro",
           "Oscura, un solo brillo inquietante",
           "Negros, rojos profundos, verde enfermizo",
           "Siluetas, nunca monstruo totalmente visible",
           "Zoom lentisimo que crea tension",
           "Muy pausado, susurrado, silencios",
           "Fundido a negro"),
    _style("mystery-stories", "Historias de misterio", "Mystery Stories",
           "mystery noir illustration, rainy street, single streetlamp, long shadows, cinematic suspense, no text",
           [(14, 16, 28), (24, 20, 16), (12, 24, 24), (28, 16, 20)],
           "-8%", 0.11, 0.0004,
           "Escena noir con una pista visual destacada y sombras largas",
           "Farola unica, lluvia, contraste noir",
           "Azul noche, ambar de farola, grises",
           "Detective o silueta con sombrero, consistente",
           "Zoom lento de sospecha",
           "Pausado, con preguntas abiertas",
           "Fundido oscuro"),
    _style("educational-explainer", "Explicativo educativo",
           "Educational Explainer",
           "clean educational flat illustration, simple icons, bright background, clear composition, no text",
           [(20, 44, 72), (72, 52, 20), (20, 64, 52), (60, 28, 72)],
           "+5%", 0.06, 0.0008,
           "Una idea por imagen, iconos grandes y claros",
           "Plana y luminosa",
           "Colores claros de pizarra escolar",
           "Personaje guia simple y consistente",
           "Zoom medio de lectura",
           "Didactico y amable",
           "Corte por concepto"),
    _style("space-universe", "Espacio y universo", "Space and Universe",
           "space documentary still, nebula, stars, cinematic scale, photorealistic, no text",
           [(10, 12, 36), (24, 12, 44), (10, 28, 40), (36, 16, 28)],
           "-5%", 0.10, 0.0005,
           "Escala cosmica: planeta o nebulosa dominando el encuadre",
           "Luz de estrellas, contraste espacial",
           "Negro espacial, violetas, cian",
           "Sin personaje; planetas, naves pequenas a escala",
           "Zoom lento de inmensidad",
           "Asombro pausado",
           "Fundido estelar"),
    _style("nature-documentary", "Documental de naturaleza",
           "Nature Documentary",
           "nature documentary still, wildlife in habitat, golden hour light, photorealistic, detailed fur and landscape, no text",
           [(20, 44, 28), (52, 44, 20), (16, 36, 44), (44, 32, 20)],
           "-5%", 0.10, 0.0005,
           "Animal en su habitat, paisaje amplio detras",
           "Hora dorada natural",
           "Verdes, dorados, cielos limpios",
           "Fauna real, comportamiento natural",
           "Zoom lento de observacion paciente",
           "Sereno, narrador de naturaleza",
           "Fundido natural"),
    _style("digital-illustration", "Ilustracion digital",
           "Digital Illustration",
           "modern digital illustration, painterly brush strokes, rich color, detailed scene, no text",
           [(36, 28, 64), (64, 36, 44), (24, 56, 56), (56, 48, 24)],
           "+0%", 0.08, 0.0007,
           "Escena ilustrada completa, pincelada visible",
           "Luz pintada, dramatica pero suave",
           "Rica y saturada, de portada",
           "Personaje ilustrado consistente",
           "Zoom medio de cuento ilustrado",
           "Narrativo y calido",
           "Fundido suave"),
    _style("minimalist-illustration", "Ilustracion minimalista",
           "Minimalist Illustration",
           "minimalist flat illustration, lots of negative space, two or three colors, single clear subject, no text",
           [(235, 232, 225), (225, 232, 238), (238, 228, 220), (228, 238, 230)],
           "+0%", 0.05, 0.0006,
           "Un solo sujeto, muchisimo espacio vacio alrededor",
           "Plana, sin sombras",
           "Dos o tres colores sobre fondo claro",
           "Figura minima, sin detalle facial",
           "Zoom muy suave",
           "Calmo, frases cortas",
           "Corte limpio"),
    _style("pixel-art", "Pixel art", "Pixel Art",
           "detailed pixel art scene, retro game style, limited color palette, crisp pixels, no text",
           [(24, 32, 64), (64, 32, 48), (32, 64, 48), (64, 52, 24)],
           "+5%", 0.09, 0.0008,
           "Escena de videojuego retro, pixeles grandes y claros",
           "Plana de videojuego, paleta limitada",
           "Paleta retro limitada y vibrante",
           "Personaje pixelado consistente, tipo sprite",
           "Zoom por pasos, sin suavizar",
           "Energetico, nostalgico",
           "Corte seco retro"),
    _style("comic-book", "Comic / historieta", "Comic Book",
           "comic book panel illustration, bold ink outlines, halftone dots, dramatic action pose, vibrant flat color, no text, no speech bubbles",
           [(48, 28, 72), (72, 40, 24), (24, 56, 72), (72, 60, 20)],
           "+0%", 0.09, 0.0008,
           "Vineta de comic, pose de accion dramatica, sin globos de texto",
           "Plana de comic con puntos halftone",
           "Primarios vibrantes, tinta negra gruesa",
           "Heroe de comic consistente",
           "Zoom de impacto",
           "Dinamico, con remates",
           "Corte de vineta"),
    _style("custom-style", "Estilo personalizado", "Custom Style",
           "custom visual style defined by the creator, consistent character and palette, no text",
           [(24, 28, 52), (52, 28, 44), (24, 48, 44), (48, 40, 24)],
           "+0%", 0.08, 0.0007,
           "Segun la descripcion personalizada del creador",
           "Segun descripcion personalizada",
           "Segun descripcion personalizada",
           "Personaje definido por el creador (custom_image_style en config)",
           "Zoom medio estandar",
           "Ritmo estandar",
           "Corte directo"),
]

FREDDY_STYLE_IDS = [s["id"] for s in _FREDDY]

# Alias historicos -> estilo nuevo. Los valores legacy (image_style,
# palette, voice_rate, music_volume, zoom, label) se conservan exactos.
_ALIASES = {
    "stickman": ("stickman-storytelling", "Stickman Mr. Taro"),
    "toll-tale-3d": ("3d-cartoon", "Pueblo 3D (tipo Toll Tale)"),
    "documentary": ("cinematic-documentary", "Documental cinematografico"),
    "horror": ("horror-stories", "Terror / misterio oscuro"),
    "explainer": ("educational-explainer", "Explicativo / pizarra"),
    "kids": ("2d-cartoon", "Infantil colorido"),
    "anime": ("anime", "Anime"),
    "realistic": ("realistic-photography", "Realista / foto"),
    "retro": ("historical-documentary", "Retro / historia antigua"),
    "space": ("space-universe", "Espacio / ciencia"),
}
# kids historico tenia su propio prompt; se conserva exacto en el alias.
_LEGACY_OVERRIDES = {
    "kids": {"image_style": "colorful kids cartoon, rounded shapes, "
                            "cheerful, soft pastel background, no text"},
    "explainer": {"label_es": "Explicativo / pizarra"},
}

# Explainer Studio (Why Unfolded, 17 dic 2026): estilos educativos que
# cambian de verdad prompt, composicion, luz, ritmo y subtitulos hoy.
# Diagramas tecnicos por codigo (etiquetas/flechas exactas), Manim/Blender
# y animacion 3D real: PENDING, no simulados.
_EXPLAINER = [
    _style("hybrid-educational-documentary", "Documental educativo hibrido",
           "Hybrid Educational Documentary",
           "cinematic macro photography mixed with clean technical illustration, midnight navy and turquoise accents, amber highlights, ultra detailed, no text",
           [(16,26,49),(0,221,224),(255,176,0),(247,248,250)],
           "+0%", 0.07, 0.0009,
           "Objeto familiar en primer plano, detalle ampliado, fondo limpio navy",
           "Luz de estudio suave con acento turquesa",
           "Midnight Navy #101A31, Turquoise #00DDE0, Amber #FFB000, blanco",
           "Sin personaje fijo; el objeto es el protagonista",
           "Zoom macro lento hacia el detalle clave",
           "Curiosidad progresiva, pregunta central, revelacion final",
           "Cortes limpios con fundido corto"),
    _style("3d-educational-explainer", "Explicativo 3D educativo",
           "3D Educational Explainer",
           "clean 3D render style illustration, cutaway view of object showing inner parts, soft studio lighting, navy background, turquoise and amber accents, no text",
           [(16,26,49),(0,221,224),(255,176,0),(247,248,250)],
           "+0%", 0.07, 0.0007,
           "Vista transversal o despiece centrado, piezas separadas con aire",
           "Iluminacion 3D suave y uniforme",
           "Navy, turquesa, ambar, blanco",
           "Objetos y mecanismos, sin personas",
           "Orbita lenta simulada con zoom suave",
           "Paso a paso, una idea por escena",
           "Transiciones de despiece"),
    _style("engineering-explainer", "Ingenieria explicada",
           "Engineering Explainer",
           "technical engineering visualization, exploded view of mechanical parts, precise geometry, blueprint navy background with turquoise lines, no text",
           [(16,26,49),(0,221,224),(120,160,200),(247,248,250)],
           "-3%", 0.06, 0.0006,
           "Despiece mecanico ordenado, ejes alineados",
           "Luz tecnica uniforme, sin sombras duras",
           "Azul blueprint, turquesa, blanco",
           "Maquinas y mecanismos",
           "Zoom tecnico hacia la pieza explicada",
           "Preciso, secuencial, verificable",
           "Cortes secos entre pasos"),
    _style("how-things-work", "Como funcionan las cosas",
           "How Things Work",
           "photorealistic close-up of everyday object mechanism in action, shallow depth of field, warm workshop light, ultra detailed, no text",
           [(30,30,36),(255,176,0),(0,221,224),(247,248,250)],
           "+0%", 0.08, 0.0010,
           "Primer plano macro del mecanismo funcionando",
           "Luz calida de taller",
           "Grises calidos, ambar, turquesa",
           "Manos u objeto cotidiano en uso",
           "Seguimiento suave del movimiento",
           "Pregunta simple, respuesta visual",
           "Cortes al ritmo de la accion"),
    _style("animated-infographics", "Infografias animadas",
           "Animated Infographics",
           "flat vector infographic illustration, clean shapes, navy background, turquoise and amber data highlights, minimal, no text",
           [(16,26,49),(0,221,224),(255,176,0),(247,248,250)],
           "+3%", 0.07, 0.0005,
           "Composicion de datos limpia, un grafico protagonista",
           "Plano, sin sombras",
           "Navy, turquesa, ambar, blanco",
           "Iconos y formas simples",
           "Zoom suave de enfasis",
           "Datos con ritmo, comparaciones claras",
           "Deslizamientos limpios"),
    _style("cinematic-macro-documentary", "Documental macro cinematografico",
           "Cinematic Macro Documentary",
           "extreme macro photography, microscopic detail of everyday surface, cinematic lighting, shallow depth of field, ultra detailed, no text",
           [(10,14,24),(0,221,224),(255,176,0),(200,210,220)],
           "-5%", 0.09, 0.0008,
           "Detalle microscopico llenando el encuadre",
           "Contraluz cinematografico",
           "Oscuros profundos con acentos turquesa y ambar",
           "Superficies y texturas ampliadas",
           "Desplazamiento macro lento",
           "Asombro, pausa, revelacion",
           "Fundidos lentos"),
]

# Historia 3D cinematografica (26 dic 2026, pedido por Freddy tras ver
# historias cortas animadas 3D en Instagram): personajes originales con
# cara expresiva, luz calida de cine, formato vertical 9:16 y ancla de
# personaje que se repite palabra por palabra en cada escena para que el
# personaje no cambie. Nunca nombres de estudios/personajes ajenos en la
# interfaz ni en los prompts: personajes 100% originales de Freddy.
# Hoy genera la imagen de cada escena (FLUX) + zoom suave Ken Burns; el
# movimiento animado real (caminar, voltear, gestos) necesita Wan
# (Fase F del plan A-J), por eso status="pending" y reason_es lo dice.
_CHARACTER_ANCHOR_TEMPLATE = (
    "the same original character in every scene, identical face, hair, "
    "body shape and outfit, character anchor: {character_anchor}")
_SCENE_PROMPT_TEMPLATE = (
    "{character_anchor}, {scene}, original 3D animated story character, "
    "expressive face with big readable emotions, smooth stylized 3D "
    "render, soft skin shading, detailed hair and clothing, warm "
    "cinematic lighting, golden rim light, cozy depth of field, "
    "vertical 9:16 composition, character large in frame, no text, "
    "no watermark")
_STORY_3D = [
    _style("historia-3d-cinematografica", "Historia 3D cinematografica",
           "Cinematic 3D Story",
           "original 3D animated story character, women always with the same ""beautiful curvy athletic body type, slim waist, wide hips, long ""toned legs, fitted elegant clothing, attractive and classy, never ""explicit, only the woman and her outfit change between stories, ""expressive face with "
           "big readable emotions, smooth stylized 3D render, soft skin "
           "shading, detailed hair and clothing, warm cinematic "
           "lighting, golden rim light, cozy depth of field, vertical "
           "9:16 composition, character large in frame, no text, "
           "no watermark",
           [(64, 44, 36), (36, 48, 72), (88, 60, 40), (48, 64, 80)],
           "+0%", 0.09, 0.0006,
           "Vertical 9:16, personaje grande en el encuadre, fondo con "
           "profundidad suave que cuenta donde esta",
           "Luz cinematografica calida, contraluz dorado, sombras suaves",
           "Calidos de cine: dorados, ambar, azules suaves de fondo",
           "Personaje original fijo: su descripcion (ancla) se repite "
           "palabra por palabra en cada escena; nunca personajes ni "
           "nombres de estudios ajenos",
           "Zoom suave Ken Burns hoy; movimiento animado real con Wan "
           "en la Fase F",
           "Historia corta con conflicto claro: gancho en el primer "
           "segundo, giro y remate",
           "Corte directo por escena, como serie corta vertical",
           subtitle_style=_sub(size=30),
           status="functional",
           reason_es="Las imagenes de este estilo ya se generan hoy con "
                     "FLUX y se mueven con zoom suave. El movimiento "
                     "animado real (caminar, voltear, gestos) necesita "
                     "Wan, que llega en la Fase F del plan; hasta "
                     "entonces cada escena es imagen + zoom suave.",
           extra={
               "default_format": "short",
               "original_characters_only": True,
               "character_anchor_template": _CHARACTER_ANCHOR_TEMPLATE,
               "scene_prompt_template": _SCENE_PROMPT_TEMPLATE,
               "movement_note_es": "Movimiento animado real: Fase F "
                                   "(Wan). Hoy: imagen por escena + "
                                   "zoom suave Ken Burns.",
           }),
]

STYLES = {s["id"]: s for s in _FREDDY + _EXPLAINER + _STORY_3D}
for _alias, (_target, _label) in _ALIASES.items():
    if _alias == _target:
        continue
    _entry = dict(STYLES[_target])
    _entry["id"] = _alias
    _entry["label"] = _label
    _entry["label_es"] = _label
    _entry["alias_of"] = _target
    _entry.update(_LEGACY_OVERRIDES.get(_alias, {}))
    if "image_style" in _LEGACY_OVERRIDES.get(_alias, {}):
        _entry["image_prompt_template"] = \
            "{prompt}, " + _entry["image_style"]
    STYLES[_alias] = _entry


def get_style(style_id):
    """Estilo por id (nuevo o historico). None si no existe."""
    return STYLES.get(style_id)


def list_styles(include_aliases=False):
    """Los 22 estilos de Freddy (para GET /api/styles). Con
    include_aliases=True agrega tambien los ids historicos."""
    styles = [dict(STYLES[sid]) for sid in FREDDY_STYLE_IDS]
    styles += [dict(s) for s in _EXPLAINER]
    styles += [dict(s) for s in _STORY_3D]
    if include_aliases:
        styles += [dict(s) for sid, s in STYLES.items()
                   if sid not in FREDDY_STYLE_IDS]
    return styles


def build_image_prompt(style_id, scene_prompt, cfg=None):
    """Prompt final de imagen: escena + plantilla del estilo.
    custom-style usa cfg['custom_image_style'] si Freddy lo definio."""
    cfg = cfg or {}
    style = STYLES.get(style_id, STYLES["stickman-storytelling"])
    template = style["image_prompt_template"]
    if style["id"] == "custom-style" and cfg.get("custom_image_style"):
        template = "{prompt}, " + cfg["custom_image_style"]
    return template.replace("{prompt}", (scene_prompt or "").strip())


def build_story_scene_prompt(character_anchor, scene_action,
                             style_id="historia-3d-cinematografica"):
    """Prompt de una escena de historia con personaje consistente.

    El ancla (descripcion fija del personaje original) se inserta
    palabra por palabra, sin cambiar ni una coma entre escenas: eso es
    lo que mantiene la misma cara, pelo, cuerpo y ropa en toda la
    historia. Solo cambia la accion/escena."""
    style = STYLES.get(style_id, {})
    template = style.get("scene_prompt_template") or _SCENE_PROMPT_TEMPLATE
    anchor_template = style.get("character_anchor_template") or \
        _CHARACTER_ANCHOR_TEMPLATE
    anchor = anchor_template.replace(
        "{character_anchor}", (character_anchor or "").strip())
    return template.replace("{character_anchor}", anchor).replace(
        "{scene}", (scene_action or "").strip())


def apply_preset(cfg, fmt="long", style="stickman"):
    """Aplica formato + estilo a la config. Conserva las claves
    historicas (width/height/thumb_size/subtitle_size/image_style/
    palette/voice_rate/music_volume/zoom/format/style) y agrega las
    nuevas (style_id, subtitle_style, camera_movement, etc.)."""
    f = FORMATS.get(fmt, FORMATS["long"])
    s = STYLES.get(style, STYLES["stickman"])
    cfg = dict(cfg)
    image_style = s["image_style"]
    if s["id"] == "custom-style" and cfg.get("custom_image_style"):
        image_style = cfg["custom_image_style"]
    subtitle_style = dict(s["subtitle_style"])
    subtitle_style["font_size"] = f["subtitle_size"]
    cfg.update({"width": f["width"], "height": f["height"],
                "thumb_size": f["thumb"], "subtitle_size": f["subtitle_size"],
                "image_style": image_style, "palette": s["palette"],
                "voice_rate": s["voice_rate"],
                "music_volume": s["music_volume"],
                "zoom": s["zoom"], "format": fmt, "style": style,
                "style_id": s["id"], "style_status": s["status"],
                "image_prompt_template": s["image_prompt_template"],
                "subtitle_style": subtitle_style,
                "camera_movement": s["camera_movement"],
                "narrative_rhythm": s["narrative_rhythm"],
                "transitions": s["transitions"],
                "character_notes": s["character_notes"],
                "style_default_format": s.get("default_format"),
                "character_anchor_template":
                    s.get("character_anchor_template", ""),
                "scene_prompt_template":
                    s.get("scene_prompt_template", "")})
    return cfg
