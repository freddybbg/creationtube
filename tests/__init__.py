"""Suite de pruebas de CreatorTube Fase 1 (mapea los 25 TEST de Freddy).

Correr desde la raiz del repo:  python -m unittest discover tests -v
Sin dependencias extra: solo stdlib + Pillow (ya en requirements.txt).
Los tests NO tocan datos reales: bases SQLite y salidas en carpetas
temporales, servidores ComfyUI/Ollama simulados (mock) en 127.0.0.1.
Lo que solo se puede verificar en la PC Windows de Freddy se reporta
como SKIP con el motivo exacto, nunca como PASS inventado.
"""
