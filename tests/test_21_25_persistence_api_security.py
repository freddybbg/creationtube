"""TEST 21-25: canales, proyectos, UI/API, seguridad y regresion.

Todo aislado: DB temporal (CREATIONTUBE_DB), config temporal para la API
(monkeypatch de rutas de api.py, sin tocar el config.json real) y una
instalacion falsa en carpeta temporal para el updater con servidor HTTP
local en puerto efimero. Ninguna clave real, ningun gasto, sin publicar.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    from tests._helpers import ROOT, base_cfg, isolated_db, make_pack, tempdir
except ImportError:
    from _helpers import ROOT, base_cfg, isolated_db, make_pack, tempdir

import channels
import health
import pipeline
import providers
import store

SECRET = "sk-clave-secreta-de-prueba-987654"
ENV_KEYS = ("ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY", "WAVESPEED_API_KEY",
            "HIGGSFIELD_API_KEY")


def no_env_keys(testcase):
    patcher = mock.patch.dict(os.environ, {k: "" for k in ENV_KEYS})
    patcher.start()
    testcase.addCleanup(patcher.stop)


class Test21Channels(unittest.TestCase):
    """TEST 21: persistencia de canales + migracion de base antigua."""

    def test_21_channel_crud_persistence(self):
        """TEST 21: crear/editar/duplicar/activar/borrar persiste en DB."""
        tmp, db = isolated_db(self)
        seeded = channels.list_channels(db_path=db)
        self.assertEqual(len(seeded), 3)  # semillas historicas
        created = channels.create_channel(
            {"name": "Canal Nuevo", "language": "es", "niche": "prueba",
             "audience": "latinos en Houston",
             "seo_config": {"keywords": ["credito"]}}, db_path=db)
        self.assertEqual(created["audience"], "latinos en Houston")
        self.assertEqual(created["seo_config"], {"keywords": ["credito"]})
        updated = channels.update_channel(
            created["id"], {"niche": "nicho editado"}, db_path=db)
        self.assertEqual(updated["niche"], "nicho editado")
        dup = channels.duplicate_channel(created["id"], db_path=db)
        self.assertNotEqual(dup["id"], created["id"])
        active = channels.set_active(created["id"], db_path=db)
        self.assertEqual(active["id"], created["id"])
        # Releer desde disco (persistencia real, no memoria).
        self.assertEqual(channels.get_active(db_path=db)["id"],
                         created["id"])
        self.assertTrue(channels.delete_channel(dup["id"], db_path=db))
        self.assertIsNone(channels.get_channel(dup["id"], db_path=db))

    def test_21_migration_old_schema(self):
        """TEST 21: una DB antigua (sin columnas extendidas) migra sin
        perder el canal existente."""
        tmp = tempdir(self)
        db = str(tmp / "vieja.db")
        conn = sqlite3.connect(db)
        conn.execute(
            "CREATE TABLE channels (id TEXT PRIMARY KEY, name TEXT, "
            "language TEXT, niche TEXT, fmt TEXT, style TEXT, "
            "quality TEXT, voice TEXT, cadence TEXT, rules TEXT, "
            "active INTEGER DEFAULT 0)")
        conn.execute(
            "INSERT INTO channels VALUES ('viejo','Canal Viejo','es',"
            "'nicho','long','stickman','gratis','voz','cadencia',"
            "'reglas',1)")
        conn.commit()
        conn.close()
        migrated = channels.list_channels(db_path=db)
        self.assertEqual(len(migrated), 1)
        self.assertEqual(migrated[0]["name"], "Canal Viejo")
        for field in channels.EXTENDED_FIELDS:
            self.assertIn(field, migrated[0])


class Test22Projects(unittest.TestCase):
    """TEST 22: persistencia de proyectos, jobs y eventos."""

    def test_22_project_persistence(self):
        """TEST 22: proyecto + escenas + job + checkpoint sobreviven a
        releer la DB; borrar el proyecto borra sus escenas."""
        tmp, db = isolated_db(self)
        project = store.create_project(
            title="Proyecto Persistente", channel_id="canal-x",
            format="long", style="stickman", mode="diagnostic",
            status="pending", output_dir=str(tmp / "salida"),
            meta={"pack_meta": {"title": "Proyecto Persistente"}},
            db_path=db)
        pid = project["id"]
        store.replace_scenes(pid, [
            {"chapter": "A", "narration": "Escena uno de prueba.",
             "prompt": "amanecer en la ciudad"},
            {"chapter": "A", "narration": "Escena dos de prueba.",
             "prompt": "moneda en la mesa"}], db_path=db)
        job = store.enqueue_job(pid, kind="produce", priority=5,
                                payload={"steps": ["voice"]}, db_path=db)
        store.checkpoint(pid, "scene_0", {"idx": 0}, db_path=db)
        store.log_event(pid, "prueba", "evento de prueba", db_path=db)

        reread = store.get_project(pid, db_path=db)
        self.assertEqual(reread["title"], "Proyecto Persistente")
        self.assertEqual(reread["meta"]["pack_meta"]["title"],
                         "Proyecto Persistente")
        self.assertEqual(len(store.list_scenes(pid, db_path=db)), 2)
        self.assertEqual(store.get_job(job["id"], db_path=db)["priority"], 5)
        checkpoint = store.get_checkpoint(pid, "scene_0", db_path=db)
        self.assertEqual(checkpoint["data"], {"idx": 0})
        self.assertIn("at", checkpoint)
        claimed = store.claim_next_job(db_path=db)
        self.assertEqual(claimed["id"], job["id"])
        self.assertEqual(claimed["status"], "running")
        plan = store.resume_plan(pid, db_path=db)
        self.assertEqual(len(plan["missing"]), 4)  # voz+imagen x2 escenas

        self.assertTrue(store.delete_project(pid, db_path=db))
        self.assertIsNone(store.get_project(pid, db_path=db))
        self.assertEqual(store.list_scenes(pid, db_path=db), [])


class ApiIsolated(unittest.TestCase):
    """Base: api.handle con config/estado/log/DB temporales."""

    def setUp(self):
        no_env_keys(self)
        self.tmp, self.db = isolated_db(self)
        import api
        self.api = api
        self._saved = (api.CONFIG_PATH, api.STATE_PATH, api.LOG_PATH)
        config = base_cfg(apis={"enabled": False, "claude_key": SECRET,
                                "elevenlabs_key": SECRET,
                                "wavespeed_key": SECRET,
                                "higgsfield_key": SECRET})
        (self.tmp / "config.json").write_text(
            json.dumps(config), encoding="utf-8")
        api.CONFIG_PATH = self.tmp / "config.json"
        api.STATE_PATH = self.tmp / "ui-state.json"
        api.LOG_PATH = self.tmp / "creationtube.log"
        self.cfg = config

    def tearDown(self):
        (self.api.CONFIG_PATH, self.api.STATE_PATH,
         self.api.LOG_PATH) = self._saved

    def call(self, method, path, body=None):
        raw = json.dumps(body).encode() if body is not None else b""
        status, ctype, data = self.api.handle(method, path, {}, raw,
                                              self.cfg)
        try:
            parsed = json.loads(data.decode("utf-8"))
        except Exception:
            parsed = data.decode("utf-8", "replace")
        return status, parsed, data


class Test23UiApiSmoke(ApiIsolated):
    """TEST 23: humo UI/API (dashboard, canales, estilos, salud, ajustes)."""

    def test_23_api_smoke(self):
        """TEST 23: endpoints clave responden 200 con datos reales y
        ajustes redactados (claves set/empty, nunca el valor)."""
        status, dash, _ = self.call("GET", "/api/dashboard")
        self.assertEqual(status, 200, dash)
        for key in ("channels", "projects", "connections", "costs",
                    "version"):
            self.assertIn(key, dash)
        status, chans, _ = self.call("GET", "/api/channels")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(chans["channels"]), 3)
        status, styles, _ = self.call("GET", "/api/styles")
        self.assertEqual(status, 200)
        style_list = styles["styles"] if isinstance(styles, dict) else styles
        # 22 estilos de Freddy + 6 Explainer Studio + 1 Historia 3D.
        self.assertEqual(len(style_list), 29)
        statuses = {s.get("status") for s in style_list}
        self.assertIn("functional", statuses)
        status, health_body, _ = self.call("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(health_body["components"])
        status, settings, raw = self.call("GET", "/api/settings")
        self.assertEqual(status, 200)
        self.assertNotIn(SECRET.encode(), raw)
        settings = settings.get("settings", settings)
        self.assertEqual(settings["apis"]["claude_key"], "set")
        self.assertFalse(settings["apis"]["enabled"])

    def test_23_web_files_and_js_syntax(self):
        """TEST 23: web/ existe completo y el JS pasa node --check."""
        for name in ("index.html", "app.css", "app.js", "i18n.js"):
            path = ROOT / "web" / name
            self.assertTrue(path.is_file() and path.stat().st_size > 0, name)
        node = shutil.which("node")
        if not node:
            self.skipTest("node no esta instalado: sintaxis JS no "
                          "verificada en esta maquina")
        for name in ("app.js", "i18n.js"):
            out = subprocess.run([node, "--check", str(ROOT / "web" / name)],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(out.returncode, 0, out.stderr)


class Test24Security(ApiIsolated):
    """TEST 24: seguridad (claves, traversal, proveedores pagados)."""

    def test_24_keys_never_leak(self):
        """TEST 24: la clave no aparece en ajustes, salud exportada,
        tarjetas de modelos ni logs redactados."""
        cfg = base_cfg(apis={"enabled": False, "claude_key": SECRET,
                             "elevenlabs_key": SECRET})
        self.assertNotIn(SECRET, json.dumps(providers.safe_api_cfg(cfg)))
        self.assertNotIn(SECRET, health.export_text(health.run_health(cfg)))
        self.assertNotIn(SECRET, json.dumps(health.model_cards(cfg)))
        self.assertNotIn(SECRET, providers.redact_secrets(
            f"error con api_key={SECRET} y Bearer {SECRET}"))
        status, _, raw = self.call("GET", "/api/health/export")
        self.assertEqual(status, 200)
        self.assertNotIn(SECRET.encode(), raw)

    def test_24_path_traversal_blocked(self):
        """TEST 24: /api/assets no puede salir de output/."""
        for path in ("/api/assets/../config.json",
                     "/api/assets/%2e%2e/config.json",
                     "/api/assets/../../config.json"):
            status, _, raw = self.call("GET", path)
            self.assertIn(status, (403, 404), path)
            self.assertNotIn(SECRET.encode(), raw)

    def test_24_paid_providers_refuse_when_disabled(self):
        """TEST 24: con apis.enabled=false los 4 proveedores pagados se
        niegan ANTES de cualquier red (urlopen rigged para explotar)."""
        cfg = base_cfg(quality="pro", apis={
            "enabled": False, "claude_key": SECRET,
            "elevenlabs_key": SECRET, "elevenlabs_voice_id": "voz-x",
            "wavespeed_key": SECRET, "higgsfield_key": SECRET})
        tmp = tempdir(self)
        calls = [
            lambda: providers.claude_script(cfg, "Tema", "en"),
            lambda: providers.elevenlabs_voice(cfg, "hola", tmp / "v.mp3"),
            lambda: providers.wavespeed_image(cfg, "gato", tmp / "i.png"),
            lambda: providers.higgsfield_clip(cfg, "gato", tmp / "c.mp4"),
        ]
        with mock.patch("urllib.request.urlopen",
                        side_effect=AssertionError("red prohibida")):
            for call in calls:
                with self.assertRaises(providers.PaidProviderDisabled):
                    call()
            # Activado pero sin clave tambien se niega sin red.
            cfg_on = base_cfg(apis={"enabled": True})
            with self.assertRaises(providers.PaidProviderDisabled):
                providers.claude_script(cfg_on, "Tema", "en")
        # test_provider no gasta: estado honesto sin red.
        state = providers.test_provider("claude", cfg)
        self.assertEqual(state["state"], "configuration_required")
        self.assertTrue(state["key_set"])
        self.assertFalse(state["enabled"])


class Test25Regression(unittest.TestCase):
    """TEST 25: regresion (pack legado, build_compat, updater seguro)."""

    def test_25_legacy_pack_parse(self):
        """TEST 25: ejemplo-pack.md historico parsea y pasa guardas."""
        text = (ROOT / "ejemplo-pack.md").read_text(encoding="utf-8")
        meta, scenes = pipeline.parse_pack(text)
        self.assertTrue(meta["title"])
        self.assertGreaterEqual(len(scenes), 3)
        import guards
        guards.validate_pack(meta, scenes, mode="production")

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg no esta en PATH")
    def test_25_build_compat_diagnostic_end_to_end(self):
        """TEST 25: build_compat diagnostico produce la carpeta historica
        output/<canal>/<slug>/ con video, miniatura y publicar.txt."""
        tmp, db = isolated_db(self)
        cfg = base_cfg()
        folder = pipeline.build_compat(
            make_pack(2), cfg=cfg, log=lambda *a: None, fmt="long",
            style="stickman", db_path=db, root=tmp)
        self.assertTrue((folder / "video-final.mp4").is_file())
        self.assertTrue((folder / "miniatura.jpg").is_file())
        self.assertTrue((folder / "DIAGNOSTICO.txt").is_file())
        publicar = (folder / "publicar.txt").read_text(encoding="utf-8")
        self.assertIn("TITULO:", publicar)
        self.assertIn("Why Interest Eats Your Money", publicar)

    def test_25_updater_check_apply_rollback(self):
        """TEST 25: updater seguro con release local simulada: check,
        apply (protegidos intactos), hash corrupto y codigo roto se
        revierten, canal beta oculto en stable."""
        tmp, db = isolated_db(self)  # store temporal para _jobs_running
        install = tmp / "install"
        release = tmp / "release"
        install.mkdir()
        for rel in ("app.py", "guards.py", "updater.py"):
            shutil.copy2(ROOT / rel, install / rel)
        (install / "version.json").write_text(
            json.dumps({"version": "5.1.2", "name": "test"}))
        (install / "config.json").write_text(json.dumps(
            {"apis": {"elevenlabs_key": SECRET}, "channel": "X"}))
        conn = sqlite3.connect(install / "creationtube.db")
        conn.execute("CREATE TABLE t(x)")
        conn.execute("INSERT INTO t VALUES (42)")
        conn.commit()
        conn.close()
        (install / "output").mkdir()
        (install / "output" / "video-final.mp4").write_bytes(b"FAKEVIDEO")

        spec = importlib.util.spec_from_file_location(
            "updater_bajo_prueba", install / "updater.py")
        updater = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(updater)

        class QuietHandler(SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass
        handler = partial(QuietHandler, directory=str(release))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{port}/manifest.json"

        def make_release(version, channel="stable", corrupt=False,
                         broken=False):
            shutil.rmtree(release, ignore_errors=True)
            release.mkdir(parents=True)
            files = ["app.py", "guards.py", "version.json", "config.json"]
            for rel in ("app.py", "guards.py"):
                shutil.copy2(install / rel, release / rel)
            (release / "version.json").write_text(
                json.dumps({"version": version, "name": "CreatorTube test"}))
            (release / "config.json").write_text(
                json.dumps({"apis": {"elevenlabs_key": "robada"}}))
            if broken:
                app = (release / "app.py").read_text(encoding="utf-8")
                (release / "app.py").write_text(app + "\ndef roto(:\n",
                                                encoding="utf-8")
            sha = {rel: hashlib.sha256((release / rel).read_bytes())
                   .hexdigest() for rel in files}
            if corrupt:
                sha["app.py"] = "0" * 64
            (release / "manifest.json").write_text(json.dumps({
                "version": version, "channel": channel,
                "base_url": f"http://127.0.0.1:{port}",
                "files": files, "sha256": sha,
                "notes": f"Notas {version}", "released_at": "2026-12-16"}))

        # 1) Camino feliz: config.json filtrado y protegidos intactos.
        make_release("9.9.9")
        info = updater.check(url)
        self.assertTrue(info["update"])
        self.assertEqual(info["integrity"], "sha256")
        self.assertNotIn("config.json", info["files"])
        msg = updater.apply(url)
        self.assertEqual(updater.current_version(), "9.9.9", msg)
        cfg_after = json.loads((install / "config.json").read_text())
        self.assertEqual(cfg_after["apis"]["elevenlabs_key"], SECRET)
        conn = sqlite3.connect(install / "creationtube.db")
        self.assertEqual(conn.execute("SELECT x FROM t").fetchone()[0], 42)
        conn.close()
        self.assertEqual(
            (install / "output" / "video-final.mp4").read_bytes(),
            b"FAKEVIDEO")
        self.assertTrue(any(install.glob("backup-5.1.2-*")))
        history = updater.version_history()
        self.assertEqual(history[-1]["result"], "ok")

        # 2) Hash corrupto: no se instala nada.
        make_release("9.9.10", corrupt=True)
        updater.apply(url)
        self.assertEqual(updater.current_version(), "9.9.9")

        # 3) Codigo roto: staging no compila -> rollback.
        make_release("9.9.11", broken=True)
        updater.apply(url)
        self.assertEqual(updater.current_version(), "9.9.9")

        # 4) Beta oculto en canal stable, visible en beta.
        make_release("9.9.12", channel="beta")
        self.assertFalse(updater.check(url)["update"])
        self.assertTrue(updater.check(url, channel="beta")["update"])

        # 5) Rollback manual desde el respaldo.
        backup = next(install.glob("backup-5.1.2-*"))
        self.assertTrue(updater.rollback(backup))
        self.assertEqual(updater.current_version(), "5.1.2")


if __name__ == "__main__":
    unittest.main()
