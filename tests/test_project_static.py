# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from pathlib import Path
from functools import partial
from collections import Counter
from http.client import HTTPConnection
from contextlib import redirect_stderr
import hashlib
import io
import json
import re
import socket
import struct
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

import scripts.run_local_server as local_server_module
from scripts.run_local_server import BoundedThreadingHTTPServer, NoCacheHandler, ObsHub, OBS_SNAPSHOT_MAX_BYTES
from scripts.verify_vendor_checksums import verify_checksum_file

ROOT = Path(__file__).resolve().parents[1]
DEMO_AVATAR_DIR = ROOT / "assets" / "demo-avatar"


class QuietNoCacheHandler(NoCacheHandler):
    def log_message(self, format: str, *args) -> None:
        return


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class ProjectStaticTests(unittest.TestCase):
    def read_text(self, relative: str) -> str:
        return (ROOT / relative).read_text(encoding="utf-8")

    def csp_directive_map(self, csp: str) -> dict[str, str]:
        directives: dict[str, str] = {}
        for directive in csp.split(";"):
            normalized = " ".join(directive.split())
            if not normalized:
                continue
            name = normalized.split(" ", 1)[0]
            directives[name] = normalized
        return directives

    def start_local_test_server(self):
        handler = partial(QuietNoCacheHandler, directory=str(ROOT))
        server = BoundedThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, thread

    def python_string_constant(self, source: str, name: str) -> str:
        match = re.search(rf"{re.escape(name)}\s*=\s*\((.*?)\)", source, re.S)
        self.assertIsNotNone(match, name)
        return "".join(re.findall(r'"([^"]*)"', match.group(1)))

    def js_function_body(self, source: str, signature: str) -> str:
        start = source.index(signature)
        # 引数の分割代入（({ reason = "" } = {})）の { を本体と取り違えないよう、引数の ) の後から本体を探す。
        params_open = source.find("(", start)
        first_brace = source.index("{", start)
        body_search_from = start
        if 0 <= params_open < first_brace:
            body_search_from = self.js_matching_index(source, params_open, "(", ")")
        brace = source.index("{", body_search_from)
        close = self.js_matching_index(source, brace, "{", "}")
        return source[brace + 1:close]

    def js_matching_index(self, source: str, open_index: int, open_char: str, close_char: str) -> int:
        # open_index の括弧に対応する閉じ括弧の位置を返す（文字列・コメントの中は飛ばす）。
        depth = 0
        quote: str | None = None
        escaped = False
        line_comment = False
        block_comment = False
        for index in range(open_index, len(source)):
            char = source[index]
            nxt = source[index + 1] if index + 1 < len(source) else ""

            if line_comment:
                if char == "\n":
                    line_comment = False
                continue
            if block_comment:
                if char == "*" and nxt == "/":
                    block_comment = False
                continue
            if quote:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote:
                    quote = None
                continue

            if char == "/" and nxt == "/":
                line_comment = True
                continue
            if char == "/" and nxt == "*":
                block_comment = True
                continue
            if char in {'"', "'", "`"}:
                quote = char
                continue
            if char == open_char:
                depth += 1
                continue
            if char == close_char:
                depth -= 1
                if depth == 0:
                    return index
        self.fail(f"Could not find the matching {close_char} at {open_index}")

    def png_size(self, path: Path) -> tuple[int, int]:
        with path.open("rb") as file:
            self.assertEqual(file.read(8), b"\x89PNG\r\n\x1a\n", path.name)
            length = struct.unpack(">I", file.read(4))[0]
            self.assertEqual(file.read(4), b"IHDR", path.name)
            data = file.read(length)
        return struct.unpack(">II", data[:8])

    def iter_public_paths(self):
        # 公開される物（git が追跡している物と、まだ追加していないが無視されていない物）だけを見る。
        # 手元の .venv・node_modules・settings/ などに入った物で、検査が落ちないように。
        try:
            listed = subprocess.run(
                ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                cwd=ROOT,
                capture_output=True,
                check=True,
            ).stdout.decode("utf-8")
        except (OSError, subprocess.CalledProcessError):
            listed = None
        if listed is None:
            # git が使えない時（展開しただけのフォルダなど）は、よくある手元のフォルダを除いて全部を見る。
            local_only = {".git", "__pycache__", ".venv", "venv", "node_modules"}
            for path in ROOT.rglob("*"):
                if local_only.intersection(path.relative_to(ROOT).parts):
                    continue
                yield path
            return
        for name in sorted(set(listed.split("\0")) - {""}):
            path = ROOT / name
            if path.exists():
                yield path

    def test_public_release_files_exist(self) -> None:
        for relative in [
            "README.md",
            "LICENSE",
            "ASSET_LICENSE.md",
            "THIRD_PARTY_NOTICES.md",
            ".github/CONTRIBUTING.md",
            ".github/CODE_OF_CONDUCT.md",
            ".github/SECURITY.md",
            ".github/SUPPORT.md",
            "CHANGELOG.md",
            ".editorconfig",
            ".gitattributes",
            ".gitignore",
            ".github/workflows/ci.yml",
            ".github/pull_request_template.md",
            ".github/ISSUE_TEMPLATE/bug_report.yml",
            ".github/ISSUE_TEMPLATE/feature_request.yml",
            ".github/ISSUE_TEMPLATE/config.yml",
            "docs/usage.md",
            "assets/demo-avatar/README.md",
            "assets/demo-avatar/ASSET_NOTICE.md",
            "assets/demo-avatar02/README.md",
            "assets/demo-avatar02/ASSET_NOTICE.md",
            "assets/demo-avatar03/README.md",
            "assets/demo-avatar03/ASSET_NOTICE.md",
        ]:
            self.assertTrue((ROOT / relative).exists(), relative)

    def test_demo_avatar_assets_are_present_and_1024x1536_png(self) -> None:
        self.assertTrue(DEMO_AVATAR_DIR.is_dir())
        for filename in [
            "back-hair.png",
            "front-hair.png",
            "eyes-open-mouth-closed.png",
            "eyes-open-mouth-half.png",
            "eyes-open-mouth-open.png",
            "eyes-closed-mouth-closed.png",
            "eyes-closed-mouth-half.png",
            "eyes-closed-mouth-open.png",
        ]:
            path = DEMO_AVATAR_DIR / filename
            self.assertTrue(path.is_file(), filename)
            self.assertEqual(self.png_size(path), (1024, 1536), filename)

        item_path = DEMO_AVATAR_DIR / "items" / "body.png"
        self.assertTrue(item_path.is_file())
        self.assertEqual(self.png_size(item_path), (1024, 1536), item_path.name)
        hairpin_path = DEMO_AVATAR_DIR / "items" / "hairpin.png"
        self.assertTrue(hairpin_path.is_file())
        self.assertEqual(self.png_size(hairpin_path), (1024, 1536), hairpin_path.name)

    def test_demo_avatar02_assets_are_present_and_900x900_png(self) -> None:
        demo2_dir = ROOT / "assets" / "demo-avatar02"
        self.assertTrue(demo2_dir.is_dir())
        for filename in [
            "back-hair.png",
            "front-hair.png",
            "eyes-open-mouth-closed.png",
            "eyes-open-mouth-half.png",
            "eyes-open-mouth-open.png",
            "eyes-closed-mouth-closed.png",
            "eyes-closed-mouth-half.png",
            "eyes-closed-mouth-open.png",
            "eye-highlight.png",
        ]:
            path = demo2_dir / filename
            self.assertTrue(path.is_file(), filename)
            self.assertEqual(self.png_size(path), (900, 900), filename)

    def test_demo_avatar03_assets_are_present_and_1024x1024_png(self) -> None:
        demo3_dir = ROOT / "assets" / "demo-avatar03"
        self.assertTrue(demo3_dir.is_dir())
        for filename in [
            "back-hair.png",
            "front-hair.png",
            "eyes-open-mouth-closed.png",
            "eyes-open-mouth-half.png",
            "eyes-open-mouth-open.png",
            "eyes-closed-mouth-closed.png",
            "eyes-closed-mouth-half.png",
            "eyes-closed-mouth-open.png",
        ]:
            path = demo3_dir / filename
            self.assertTrue(path.is_file(), filename)
            self.assertEqual(self.png_size(path), (1024, 1024), filename)

        for filename in ["body.png", "ribbon.png", "hairpin.png"]:
            path = demo3_dir / "items" / filename
            self.assertTrue(path.is_file(), filename)
            self.assertEqual(self.png_size(path), (1024, 1024), filename)

    def test_avatar_image_size_is_not_fixed_to_1024x1536(self) -> None:
        app = self.read_text("app.js")
        self.assertIn("const DEFAULT_AVATAR_IMAGE_SIZE = { w: 1024, h: 1536 }", app)
        self.assertIn("function setAvatarImageSize(width, height)", app)
        self.assertIn("function validateAvatarImageSetDimensions(loadedImages)", app)
        self.assertIn("function scaleSettingsPayloadForAvatarSize(payload, fromSize, toSize)", app)
        self.assertIn("const DEMO_AVATAR02_SOURCE_KIND = \"asset-demo-avatar02\"", app)
        self.assertIn("const DEMO_AVATAR03_SOURCE_KIND = \"asset-demo-avatar03\"", app)
        self.assertIn("async function ensureDemoAvatar02CharacterProfile()", app)
        self.assertIn("async function ensureDemoAvatar03CharacterProfile()", app)

        validate_body = self.js_function_body(app, "function validateAvatarImageDimensions(")
        self.assertNotIn("width !== CROP.w || height !== CROP.h", validate_body)

        load_assets_body = self.js_function_body(app, "async function loadAssets(")
        self.assertIn("expectedAvatarSize = validateAvatarImageDimensions(image, key, expectedAvatarSize)", load_assets_body)
        self.assertIn("applyLoadedAvatarImages(loadedImages)", load_assets_body)

    def test_default_avatar_settings_match_public_demo_avatar(self) -> None:
        settings = json.loads((DEMO_AVATAR_DIR / "default-settings.json").read_text(encoding="utf-8"))
        state = settings["state"]
        expected_state = {
            "rangeLeft": 35,
            "rangeRight": 35,
            "rangeUp": 10,
            "rangeDown": 25,
            "angleXDeform": 60,
            "faceTurnDepth": 200,
            "faceTurnVertical": 150,
            "avatarSize": 87,
            "avatarX": -163,
            "avatarY": -80,
            "hairWarp": 120,
            "frontHairShadowStrength": 60,
            "bgColor": "#FFF8EE",
        }
        for key, value in expected_state.items():
            self.assertEqual(state.get(key), value, key)
        self.assertEqual(settings["avatarImageSize"], {"width": 1024, "height": 1536})
        self.assertEqual(settings["outputSettings"]["obsPreset"], "standard")
        self.assertIn("deformers", settings)
        self.assertEqual(settings["activeItemLayerId"], 2)
        self.assertEqual(len(settings["itemLayers"]), 2)
        body_item = settings["itemLayers"][0]
        self.assertEqual(body_item["file"], "items/body.png")
        self.assertEqual(body_item["name"], "body.png")
        self.assertEqual(body_item["slot"], "faceBack")
        self.assertTrue(body_item["locked"])
        hairpin_item = settings["itemLayers"][1]
        self.assertEqual(hairpin_item["file"], "items/hairpin.png")
        self.assertEqual(hairpin_item["name"], "hairpin.png")
        self.assertEqual(hairpin_item["slot"], "frontHairFront")
        self.assertEqual(hairpin_item["x"], 0)
        self.assertEqual(hairpin_item["y"], 0)
        self.assertEqual(hairpin_item["scale"], 100)
        self.assertEqual(hairpin_item["followStrength"], 75)
        self.assertTrue(hairpin_item["locked"])

    def test_demo_avatar02_settings_match_public_demo_avatar(self) -> None:
        settings = json.loads((ROOT / "assets" / "demo-avatar02" / "default-settings.json").read_text(encoding="utf-8"))
        state = settings["state"]
        expected_state = {
            "rangeLeft": 60,
            "rangeRight": 60,
            "rangeUp": 30,
            "rangeDown": 30,
            "angleXDeform": 15,
            "faceTurnDepth": 10,
            "faceTurnVertical": 119,
            "avatarSize": 65,
            "avatarX": -169,
            "avatarY": -33,
            "hairWarp": 80,
            "frontHairShadowStrength": 60,
            "bgColor": "#FFF8EE",
        }
        for key, value in expected_state.items():
            self.assertEqual(state.get(key), value, key)
        self.assertEqual(settings["avatarImageSize"], {"width": 900, "height": 900})
        self.assertEqual(settings["outputSettings"]["obsPreset"], "standard")
        self.assertIn("deformers", settings)
        self.assertIsNone(settings["activeItemLayerId"])
        self.assertEqual(settings["itemLayers"], [])

    def test_demo_avatar03_settings_include_three_locked_items(self) -> None:
        settings = json.loads((ROOT / "assets" / "demo-avatar03" / "default-settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["avatarImageSize"], {"width": 1024, "height": 1024})
        self.assertIn("deformers", settings)
        self.assertEqual(settings["state"]["avatarSize"], 90)
        self.assertEqual(settings["state"]["avatarX"], -158)
        self.assertEqual(settings["state"]["avatarY"], 111)
        self.assertEqual(settings["activeItemLayerId"], 1)
        self.assertEqual(len(settings["itemLayers"]), 3)
        expected = [
            ("items/body.png", "faceBack", -5, 103),
            ("items/ribbon.png", "faceBack", 0, 100),
            ("items/hairpin.png", "frontHairFront", 0, 100),
        ]
        for layer, (file, slot, y, scale) in zip(settings["itemLayers"], expected):
            self.assertEqual(layer["file"], file)
            self.assertEqual(layer["slot"], slot)
            self.assertEqual(layer["x"], 0)
            self.assertEqual(layer["y"], y)
            self.assertEqual(layer["scale"], scale)
            self.assertTrue(layer["locked"])

    def test_demo_avatar_paths_are_current(self) -> None:
        app = self.read_text("app.js")
        readme = self.read_text("README.md")
        usage = self.read_text("docs/usage.md")
        self.assertIn("assets/demo-avatar/back-hair.png", app)
        self.assertIn("assets/demo-avatar02/back-hair.png", app)
        self.assertIn("assets/demo-avatar03/back-hair.png", app)
        self.assertIn('const DEFAULT_SETTINGS_URL = "assets/demo-avatar/default-settings.json"', app)
        self.assertIn('const DEMO_AVATAR02_SETTINGS_URL = "assets/demo-avatar02/default-settings.json"', app)
        self.assertIn("assets/demo-avatar/", readme)
        self.assertIn("assets/demo-avatar02/", readme)
        self.assertIn("assets/demo-avatar03/", readme)
        self.assertIn("使い方 / Usage", usage)
        self.assertIn("Codex / Claude Code", usage)
        self.assertIn("同じキャンバスサイズ・同じ位置合わせ", usage)
        old_character_dir = "new" + "-character"
        old_character_path = f"assets/characters/{old_character_dir}/"
        self.assertFalse((ROOT / "assets" / "characters").exists())
        self.assertNotIn(old_character_path, app)
        self.assertNotIn(old_character_path, readme)
        self.assertNotIn("assets/characters/", app)
        self.assertNotIn("assets/characters/", readme)

    def test_initial_background_is_cream_not_chromakey(self) -> None:
        app = self.read_text("app.js")
        html = self.read_text("index.html")
        usage = self.read_text("docs/usage.md")
        self.assertIn('bgColor: "#FFF8EE"', app)
        self.assertIn('id="backgroundReadout">クリーム</strong>', html)
        self.assertIn('data-bg="#FFF8EE" aria-pressed="true"', html)
        self.assertIn('data-bg="#00FF00" aria-pressed="false"', html)
        self.assertIn('id="backgroundColorInput" class="color-input" type="color" value="#FFF8EE"', html)
        self.assertIn('default is `クリーム (#FFF8EE)`', usage)

    def test_public_readme_explains_ai_assisted_pngtuber_workflow(self) -> None:
        readme = self.read_text("README.md")
        self.assertIn("表情差分PNG + 前髪 + 後ろ髪", readme)
        self.assertIn("Codex / Claude Code", readme)
        self.assertIn("使い方 / Usage", readme)
        self.assertIn("すべて透過PNG", readme)
        self.assertIn("同じキャンバスサイズ・同じ位置合わせ", readme)

    def test_purupuru_package_is_documented_as_self_contained(self) -> None:
        readme = self.read_text("README.md")
        usage = self.read_text("docs/usage.md")
        html = self.read_text("index.html")
        app = self.read_text("app.js")

        for text in [
            "画像込みのポータブルな `.purupuru` アバターパッケージ",
            "元のPNG素材フォルダに依存しない",
        ]:
            self.assertIn(text, readme)

        for text in [
            "画像込みのポータブルなアバターパッケージ",
            "別PCへ渡した場合でも、`.purupuru` ファイルがあればキャラを読み込めます",
            "別PCへ移行する場合は、素材フォルダではなく `.purupuru` を渡すのが安全",
        ]:
            self.assertIn(text, usage)

        self.assertIn("画像込み .purupuru 保存", html)
        self.assertIn("元PNGの場所に依存しないため、バックアップや別PCへの移行に使えます", html)
        self.assertIn("調整値を画像込みで保存しました", app)

    def test_license_is_apache_2_and_assets_are_separate(self) -> None:
        license_text = self.read_text("LICENSE")
        readme = self.read_text("README.md")
        asset_license = self.read_text("ASSET_LICENSE.md")
        self.assertIn("Apache License", license_text)
        self.assertIn("Version 2.0", license_text)
        self.assertIn("Copyright 2026 masa", license_text)
        self.assertNotIn("PuruPuru PNGTuber " + "Custom " + "Lic" + "ense", license_text)
        self.assertNotIn("not an " + "OSI-approved open source license", license_text)
        self.assertIn("Software code and documentation text are licensed under the [Apache License 2.0](./LICENSE)", readme)
        self.assertIn("The software code and documentation text are licensed under [Apache License 2.0](./LICENSE)", asset_license)
        self.assertIn("The Apache-2.0 license does not grant rights to the bundled demo avatar", asset_license)

    def test_asset_license_keeps_demo_assets_separate(self) -> None:
        asset_license = self.read_text("ASSET_LICENSE.md")
        avatar_notice = self.read_text("assets/demo-avatar/ASSET_NOTICE.md")
        self.assertIn("The software code and documentation text are licensed under [Apache License 2.0](./LICENSE)", asset_license)
        self.assertIn("does not grant rights to the bundled demo avatar", asset_license)
        self.assertIn("assets/demo-avatar/**", asset_license)
        self.assertIn("assets/demo-avatar03/**", asset_license)
        self.assertIn("not free character assets", avatar_notice)
        self.assertIn("not governed by the Apache-2.0 software license", self.read_text("assets/demo-avatar/README.md"))
        self.assertIn("AI training", asset_license)

    def test_primary_source_files_have_spdx_identifier(self) -> None:
        expected = "SPDX-License-Identifier: Apache-2.0"
        for relative in [
            "app.js",
            "index.html",
            "styles.css",
            "scripts/run_local_server.py",
            "tests/test_project_static.py",
            "run_local_server.bat",
            "run_local_server.sh",
        ]:
            self.assertIn(expected, self.read_text(relative), relative)

    def test_third_party_notices_cover_mediapipe(self) -> None:
        app = self.read_text("app.js")
        html = self.read_text("index.html")
        server = self.read_text("scripts/run_local_server.py")
        notices = self.read_text("THIRD_PARTY_NOTICES.md")
        self.assertIn('const MEDIAPIPE_VENDOR_ROOT = new URL("vendor/mediapipe/", window.location.href)', app)
        self.assertIn('const MEDIAPIPE_TASKS_VISION_VERSION = "0.10.35"', app)
        self.assertIn("@mediapipe/tasks-vision@0.10.35", notices)
        self.assertIn("vendor/mediapipe/tasks-vision/0.10.35/vision_bundle.mjs", notices)
        self.assertIn("vendor/mediapipe/face_landmarker/float16/face_landmarker.task", notices)
        self.assertIn("Apache License 2.0", notices)
        self.assertNotIn("https://cdn.jsdelivr.net", app)
        self.assertNotIn("https://storage.googleapis.com", app)
        self.assertNotIn("https://cdn.jsdelivr.net", html)
        self.assertNotIn("https://storage.googleapis.com", server)

    def test_csp_matches_external_urls_and_server_header(self) -> None:
        app = self.read_text("app.js")
        html = self.read_text("index.html")
        server = self.read_text("scripts/run_local_server.py")
        external_hosts = {re.match(r"https://([^/]+)", url).group(1) for url in re.findall(r"https://[^\"']+", app)}
        for host in external_hosts:
            self.assertIn(f"https://{host}", html)
            self.assertIn(f"https://{host}", server)
        self.assertNotIn(" file:", html)

        meta_match = re.search(r'http-equiv="Content-Security-Policy"\s+content="([^"]+)"', html, re.S)
        self.assertIsNotNone(meta_match)
        server_csp = self.python_string_constant(server, "CONTENT_SECURITY_POLICY")
        html_directives = self.csp_directive_map(meta_match.group(1))
        server_directives = self.csp_directive_map(server_csp)
        self.assertEqual(
            html_directives,
            {key: value for key, value in server_directives.items() if key != "frame-ancestors"},
        )
        self.assertEqual(server_directives["frame-ancestors"], "frame-ancestors 'none'")

    def test_server_security_and_obs_helpers_exist(self) -> None:
        server = self.read_text("scripts/run_local_server.py")
        self.assertIn('TRUSTED_API_HOSTS = {"127.0.0.1", "localhost"}', server)
        self.assertIn("def is_trusted_api_client(self) -> bool:", server)
        self.assertIn("def is_trusted_api_read_request(self) -> bool:", server)
        self.assertIn("def is_trusted_api_request(self) -> bool:", server)
        self.assertIn("class BoundedThreadingHTTPServer(ThreadingHTTPServer):", server)
        self.assertIn("daemon_threads = True", server)
        self.assertIn("MAX_LOCAL_SERVER_THREADS = 64", server)
        self.assertIn("REQUEST_BODY_READ_TIMEOUT_SECONDS = 2.0", server)
        self.assertIn('content_type != "application/json"', server)
        self.assertIn('if "\\\\" in request_path:', server)
        self.assertIn("while self._seq == last_seq:", server)
        self.assertIn('request_path == "/api/obs/input"', server)
        self.assertIn('request_path == "/api/obs/snapshot"', server)
        self.assertIn('request_path == "/api/obs/config"', server)
        self.assertIn('request_path == "/api/obs/events"', server)
        self.assertIn("OBS_SNAPSHOT_MAX_BYTES = 24 * 1024 * 1024", server)
        self.assertIn("CONTENT_SECURITY_POLICY = (", server)
        self.assertIn("Content-Security-Policy", server)
        self.assertIn("X-Content-Type-Options", server)
        self.assertIn("Permissions-Policy", server)
        self.assertIn("except (json.JSONDecodeError, UnicodeDecodeError, ValueError):", server)
        self.assertNotIn("except Exception:", server)

    def test_local_server_security_headers_and_api_guards_runtime(self) -> None:
        server, thread = self.start_local_test_server()
        host, port = server.server_address

        def request(method: str, path: str, body: str | None = None, headers: dict[str, str] | None = None):
            connection = HTTPConnection(host, port, timeout=5)
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            payload = response.read()
            connection.close()
            return response, payload

        def request_with_declared_length(path: str, declared_length: int, body: bytes):
            connection = HTTPConnection(host, port, timeout=5)
            connection.putrequest("POST", path)
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Origin", f"http://127.0.0.1:{port}")
            connection.putheader("Content-Length", str(declared_length))
            connection.endheaders()
            connection.send(body)
            response = connection.getresponse()
            payload = response.read()
            connection.close()
            return response, payload

        try:
            response, _ = request("GET", "/")
            self.assertEqual(response.status, 200)
            csp = response.getheader("Content-Security-Policy")
            self.assertIsNotNone(csp)
            csp_directives = self.csp_directive_map(csp)
            self.assertEqual(csp_directives["object-src"], "object-src 'none'")
            self.assertEqual(csp_directives["base-uri"], "base-uri 'none'")
            for directive_name in ["script-src", "connect-src"]:
                tokens = csp_directives[directive_name].split()[1:]
                self.assertNotIn("'unsafe-inline'", tokens)
                self.assertNotIn("'unsafe-eval'", tokens)
                self.assertNotIn("*", tokens)
                self.assertNotIn("data:", tokens)
            self.assertEqual(response.getheader("X-Content-Type-Options"), "nosniff")
            self.assertEqual(response.getheader("Permissions-Policy"), "camera=(self), microphone=(self)")

            response, _ = request("GET", "/.git/config")
            self.assertEqual(response.status, 404)

            response, _ = request("GET", "/%2e%2e/app.js")
            self.assertEqual(response.status, 404)

            response, _ = request("GET", "/avatar%5Cbody.png")
            self.assertEqual(response.status, 404)

            response, _ = request("GET", "/api/obs/snapshot", headers={"Host": "evil.example"})
            self.assertEqual(response.status, 403)

            response, _ = request("GET", "/api/obs/config", headers={"Origin": "https://example.com"})
            self.assertEqual(response.status, 403)

            response, _ = request("GET", "/api/obs/events", headers={"Referer": "https://example.com/page"})
            self.assertEqual(response.status, 403)

            body = '{"preset":"light"}'
            response, _ = request(
                "POST",
                "/api/obs/config",
                body,
                {
                    "Content-Type": "application/json",
                    "Origin": "https://example.com",
                },
            )
            self.assertEqual(response.status, 403)

            response, _ = request(
                "POST",
                "/api/obs/config",
                body,
                {
                    "Content-Type": "application/json",
                    "Referer": "https://example.com/page",
                },
            )
            self.assertEqual(response.status, 403)

            response, _ = request(
                "POST",
                "/api/obs/config",
                body,
                {
                    "Content-Type": "text/plain",
                    "Origin": f"http://127.0.0.1:{port}",
                },
            )
            self.assertEqual(response.status, 403)

            response, _ = request(
                "POST",
                "/api/obs/config",
                "{invalid-json",
                {
                    "Content-Type": "application/json",
                    "Origin": f"http://127.0.0.1:{port}",
                },
            )
            self.assertEqual(response.status, 400)

            response, _ = request(
                "POST",
                "/api/obs/input",
                json.dumps({"text": "x" * (70 * 1024)}),
                {
                    "Content-Type": "application/json",
                    "Origin": f"http://127.0.0.1:{port}",
                },
            )
            self.assertEqual(response.status, 400)

            response, _ = request_with_declared_length(
                "/api/obs/snapshot",
                OBS_SNAPSHOT_MAX_BYTES + 1,
                b"{}",
            )
            self.assertEqual(response.status, 400)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_local_server_static_whitelist_and_api_runtime_edges(self) -> None:
        server, thread = self.start_local_test_server()
        host, port = server.server_address

        def request(method: str, path: str, body: str | None = None, headers: dict[str, str] | None = None):
            connection = HTTPConnection(host, port, timeout=5)
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            payload = response.read()
            connection.close()
            return response, payload

        def trusted_headers() -> dict[str, str]:
            return {
                "Content-Type": "application/json",
                "Origin": f"http://127.0.0.1:{port}",
            }

        def raw_status(request_bytes: bytes) -> int:
            with socket.create_connection((host, port), timeout=5) as sock:
                sock.sendall(request_bytes)
                response = sock.recv(4096)
            status_line = response.split(b"\r\n", 1)[0].decode("ascii", "replace")
            return int(status_line.split()[1])

        try:
            response, _ = request("GET", "/index.html")
            self.assertEqual(response.status, 200)

            for blocked_path in ["/README.md", "/scripts/run_local_server.py", "/.github/SECURITY.md"]:
                with self.subTest(path=blocked_path):
                    response, _ = request("GET", blocked_path)
                    self.assertEqual(response.status, 404)

            response, _ = request(
                "POST",
                "/api/obs/config",
                json.dumps({"preset": "not-a-preset"}),
                trusted_headers(),
            )
            self.assertEqual(response.status, 200)
            response, payload = request("GET", "/api/obs/config")
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(payload.decode("utf-8"))["preset"], "light")

            chunked_request = (
                f"POST /api/obs/config HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{port}\r\n"
                f"Origin: http://127.0.0.1:{port}\r\n"
                "Content-Type: application/json\r\n"
                "Transfer-Encoding: chunked\r\n"
                "\r\n"
                "11\r\n{\"preset\":\"high\"}\r\n"
                "0\r\n\r\n"
            ).encode("ascii")
            self.assertEqual(raw_status(chunked_request), 400)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_local_server_checks_host_for_static_files_and_sends_cache_control_once(self) -> None:
        server, thread = self.start_local_test_server()
        host, port = server.server_address
        try:
            for method in ["GET", "HEAD"]:
                for request_host, expected in [(f"127.0.0.1:{port}", 200), (f"localhost:{port}", 200), (f"evil.example:{port}", 403)]:
                    with self.subTest(method=method, host=request_host):
                        connection = HTTPConnection(host, port, timeout=5)
                        connection.request(method, "/index.html", headers={"Host": request_host})
                        response = connection.getresponse()
                        response.read()
                        connection.close()
                        self.assertEqual(response.status, expected)
            stream = HTTPConnection(host, port, timeout=5)
            try:
                stream.request("GET", "/api/obs/events")
                response = stream.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers.get_all("Cache-Control"), ["no-store"])
            finally:
                stream.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_local_server_serves_runtime_assets(self) -> None:
        server, thread = self.start_local_test_server()
        host, port = server.server_address

        def head(path: str):
            connection = HTTPConnection(host, port, timeout=5)
            connection.request("HEAD", path)
            response = connection.getresponse()
            response.read()
            connection.close()
            return response

        try:
            for path in [
                "/index.html",
                "/styles.css",
                "/app.js",
                "/favicon.ico",
                "/vendor/fonts/zen-maru-gothic/fonts.css",
                "/vendor/fonts/zen-maru-gothic/zen-maru-gothic-500-001.woff2",
                "/assets/demo-avatar/default-settings.json",
                "/assets/demo-avatar/back-hair.png",
                "/assets/demo-avatar02/default-settings.json",
                "/assets/demo-avatar02/front-hair.png",
                "/assets/demo-avatar03/default-settings.json",
                "/assets/demo-avatar03/items/body.png",
                "/vendor/mediapipe/tasks-vision/0.10.35/vision_bundle.mjs",
                "/vendor/mediapipe/tasks-vision/0.10.35/wasm/vision_wasm_internal.wasm",
                "/vendor/mediapipe/face_landmarker/float16/face_landmarker.task",
            ]:
                with self.subTest(path=path):
                    response = head(path)
                    self.assertEqual(response.status, 200)
                    self.assertIsNotNone(response.getheader("Content-Length"))
                    self.assertIsNotNone(response.getheader("Content-Security-Policy"))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_local_server_timeout_before_request_path_is_quiet(self) -> None:
        handler = NoCacheHandler.__new__(NoCacheHandler)
        handler.client_address = ("127.0.0.1", 0)
        handler.requestline = ""

        stderr = io.StringIO()
        with redirect_stderr(stderr):
            handler.log_message("Request timed out: %r", TimeoutError("timed out"))

        self.assertEqual(stderr.getvalue(), "")

    def test_local_server_sse_runtime_normal_path(self) -> None:
        # ほかの検査が残した OBS の状態に左右されないよう、新しい ObsHub で動かす。
        hub = ObsHub()
        patcher = mock.patch.object(local_server_module, "OBS_HUB", hub)
        patcher.start()
        self.addCleanup(patcher.stop)
        server, thread = self.start_local_test_server()
        host, port = server.server_address
        stream = HTTPConnection(host, port, timeout=5)
        try:
            # 前のサーバーの大きい番号で再接続しても、新しいイベントを受け取れる。
            stream.request("GET", "/api/obs/events?lastEventId=999999")
            response = stream.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(response.getheader("Content-Type"), "text/event-stream; charset=utf-8")

            post = HTTPConnection(host, port, timeout=5)
            body = json.dumps({"text": "hello"})
            post.request(
                "POST",
                "/api/obs/input",
                body=body,
                headers={
                    "Content-Type": "application/json",
                    "Origin": f"http://127.0.0.1:{port}",
                },
            )
            post_response = post.getresponse()
            post_response.read()
            post.close()
            self.assertEqual(post_response.status, 200)

            lines: list[str] = []
            for _ in range(8):
                line = response.fp.readline().decode("utf-8")
                lines.append(line)
                if line == "\n":
                    break
            event_text = "".join(lines)
            self.assertIn("event: input\n", event_text)
            self.assertIn('"text":"hello"', event_text)
            # id にはサーバーの起動ごとの印が付く（再接続の時に、前のサーバーの番号と見分けるため）。
            self.assertIn(f"id: {hub.boot_id}-1\n", event_text)
        finally:
            stream.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_obs_hub_keeps_latest_of_each_event_type(self) -> None:
        # 毎秒 20〜30 回の input が、SSE で送る前の snapshot・config を上書きして消さないこと。
        hub = ObsHub()
        hub.set_snapshot({"createdAt": "s1", "version": 1, "avatarImages": {}})
        hub.set_config({"preset": "high"})
        for index in range(5):
            hub.set_input({"angleX": index / 10})
        seq, events = hub.wait_next(0, timeout=0.05)
        self.assertEqual(seq, 7)
        self.assertEqual([name for _, name, _ in events], ["snapshot", "config", "input"])
        self.assertEqual(events[0][2], {"createdAt": "s1", "version": 1})
        self.assertEqual(events[1][2], {"preset": "high"})
        self.assertEqual(events[2][2], {"angleX": 0.4})
        # 受け取った後は、それより新しい物だけ。
        hub.set_input({"angleX": 0.9})
        next_seq, next_events = hub.wait_next(seq, timeout=0.05)
        self.assertEqual(next_seq, 8)
        self.assertEqual([(name, payload) for _, name, payload in next_events], [("input", {"angleX": 0.9})])

    def test_obs_hub_resends_latest_to_unknown_ids_but_not_stale_input(self) -> None:
        clock = FakeClock()
        hub = ObsHub(clock=clock)
        hub.set_snapshot({"createdAt": "s1", "version": 1})
        hub.set_input({"angleX": 0.5})
        # 前のサーバーの id・古い形式の番号・id なしは、まだ何も受け取っていない扱い。
        for unknown_id in ["not-this-boot-999", "999", "", None]:
            self.assertEqual(hub.parse_event_id(unknown_id), 0)
        self.assertEqual(hub.parse_event_id(hub.event_id(2)), 2)
        _, fresh = hub.wait_next(0, timeout=0.05)
        self.assertEqual([name for _, name, _ in fresh], ["snapshot", "input"])
        # 古い入力（顔の向き）は送り直さない。送ると、OBS の画面が約 1.2 秒、前の向きで固まる。
        clock.now += ObsHub.INPUT_RESEND_MAX_AGE_SECONDS + 1
        seq, events = hub.wait_next(0, timeout=0.05)
        self.assertEqual(seq, 2)
        self.assertEqual([name for _, name, _ in events], ["snapshot"])

    def test_obs_page_resyncs_without_reloading_the_same_snapshot(self) -> None:
        app = self.read_text("app.js")
        # 最後に受け取った id を、そのまま再接続に渡す（最大値だと、サーバーの再起動の後に番号が合わない）。
        self.assertIn('let obsLastEventId = "";', app)
        remember_body = self.js_function_body(app, "function rememberObsEventId(")
        self.assertIn("if (id) obsLastEventId = id;", remember_body)
        connect_body = self.js_function_body(app, "function connectObsEventSource(")
        self.assertNotIn("Math.max(obsLastEventId", connect_body)
        self.assertIn('void requestObsSnapshotLoad(String(event.lastEventId || ""));', connect_body)
        # 同じ番号（サーバーが付ける）のスナップショットは、画像を読み直さない。
        request_body = self.js_function_body(app, "function requestObsSnapshotLoad(")
        self.assertIn("if (expectedRevision && expectedRevision === obsAppliedSnapshotRevision) return true;", request_body)
        load_body = self.js_function_body(app, "async function loadObsSnapshotIfAvailable(")
        self.assertIn("if (revision && revision === obsAppliedSnapshotRevision) return true;", load_body)
        self.assertIn("if (applied) obsAppliedSnapshotRevision = revision;", load_body)
        # 待っていた物より新しいスナップショットは、自分のイベントの番で当てる（間のプリセットの後）。
        self.assertIn("if (expectedRevision && revision !== expectedRevision) return false;", load_body)
        self.assertIn("return loadObsSnapshotIfAvailable(expectedRevision);", request_body)
        self.assertIn("return enqueueObsApply(() => {", request_body)
        # SSE の config も同じ列に並べ、読み込み中のスナップショットの後に当てる（古いスナップショットが新しいプリセットを上書きしない）。
        self.assertIn("void enqueueObsApply(() => applyObsPresetConfig(config, { announce: true }));", connect_body)
        self.assertNotIn("applyObsPresetConfig(sanitizeImportedJsonValue(JSON.parse(event.data))", connect_body)
        # 起動時は、イベントと関係なく最新を取りに行かない（順番が崩れるため）。つながった直後にサーバーが送り直すイベントで当てる。
        self.assertNotIn("loadObsConfigIfAvailable", app)
        self.assertEqual(app.count("requestObsSnapshotLoad("), 2)  # 定義と、SSE の snapshot の 1 か所だけ（起動時には呼ばない）
        startup_body = app[app.index("  loadAssets()\n    .then(async () => {"):]
        startup_body = startup_body[: startup_body.index("  connectObsEventSource();")]
        self.assertIn("resolveObsSnapshotLoadsReady?.();", startup_body)
        self.assertNotIn("requestObsSnapshotLoad", startup_body)

    def test_obs_snapshot_response_carries_a_unique_revision(self) -> None:
        # スナップショットの番号（イベントの id と同じ）を応答に添える。同じミリ秒の 2 つ（createdAt が同じ）も見分けられる。
        hub = ObsHub()
        self.assertEqual(hub.snapshot_response(), {})
        hub.set_snapshot({"createdAt": "same-ms", "version": 1, "avatarImages": {}})
        first = hub.snapshot_response()
        self.assertEqual(first["obsRevision"], hub.event_id(1))
        self.assertEqual(first["createdAt"], "same-ms")
        self.assertNotIn("obsRevision", hub.latest_snapshot)
        hub.set_input({"angleX": 0.1})
        hub.set_snapshot({"createdAt": "same-ms", "version": 1, "avatarImages": {}})
        second = hub.snapshot_response()
        self.assertEqual(second["obsRevision"], hub.event_id(3))
        _, events = hub.wait_next(0, timeout=0.05)
        snapshot_event = [event for event in events if event[1] == "snapshot"][0]
        self.assertEqual(hub.event_id(snapshot_event[0]), second["obsRevision"])

    def test_obs_hub_timeout_sends_no_event(self) -> None:
        # 以前は、サーバーの再起動の後に大きい番号で再接続して 10 秒何も無いと、空の input を返していた。
        hub = ObsHub()
        self.assertEqual(hub.wait_next(hub.parse_event_id("not-this-boot-99"), timeout=0.05), (0, []))
        self.assertEqual(hub.wait_next(99, timeout=0.05), (0, []))

    def test_vendor_checksum_parser_handles_binary_marker_and_escape(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            base = Path(tmp)
            payload = b"abc"
            digest = hashlib.sha256(payload).hexdigest()
            (base / "file.bin").write_bytes(payload)
            checksum_file = base / "SHASUMS256.txt"

            checksum_file.write_text(f"{digest} *file.bin\n", encoding="utf-8")
            self.assertEqual(verify_checksum_file(checksum_file), [])

            checksum_file.write_text(f"{digest}  ../escape.bin\n", encoding="utf-8")
            errors = verify_checksum_file(checksum_file)
            self.assertTrue(any("path escapes checksum directory" in error for error in errors))

            # 一覧が空なら失敗する（何も確かめずに合格しない）。
            checksum_file.write_text("# no entries\n", encoding="utf-8")
            self.assertTrue(any("no checksum entries" in error for error in verify_checksum_file(checksum_file)))
            # 形の違う値と、一覧に無いファイル（確かめられないまま配られる物）も見逃さない。
            checksum_file.write_text("abc file.bin\n", encoding="utf-8")
            self.assertTrue(any("invalid sha256" in error for error in verify_checksum_file(checksum_file)))
            checksum_file.write_text(f"{digest} *file.bin\n", encoding="utf-8")
            (base / "extra.bin").write_bytes(b"x")
            self.assertEqual(verify_checksum_file(checksum_file), ["extra.bin: not listed in SHASUMS256.txt"])

    def test_app_security_and_package_guards_exist(self) -> None:
        app = self.read_text("app.js")
        for forbidden in ["innerHTML", "eval(", "document.write"]:
            self.assertNotIn(forbidden, app)
        for expected in [
            "function sanitizeImportedJsonValue(",
            "const MAX_JSON_SANITIZE_DEPTH = 32",
            "const MAX_JSON_KEYS_PER_OBJECT = 2000",
            "const MAX_JSON_ARRAY_LENGTH = 2000",
            "const MAX_JSON_STRING_LENGTH = 4 * 1024 * 1024",
            "const MAX_JSON_DATA_URL_STRING_LENGTH = 5 * 1024 * 1024",
            "const MAX_JSON_NODE_COUNT = 50000",
            "const FORBIDDEN_JSON_KEYS",
            "value.startsWith(PNG_DATA_URL_PREFIX)",
            "function assertSafePackagePath(path)",
            "const MAX_PURUPURU_PACKAGE_SIZE = 80 * 1024 * 1024",
            "const MAX_PURUPURU_UNZIPPED_SIZE = 120 * 1024 * 1024",
            "const ZIP_LOCAL_FILE_HEADER_SIG = 0x04034b50",
            "const ZIP_CENTRAL_DIRECTORY_SIG = 0x02014b50",
            "const ZIP_END_OF_CENTRAL_DIRECTORY_SIG = 0x06054b50",
            "const nextTotal = totalSize + compressedSize",
            "if (nextTotal > MAX_PURUPURU_UNZIPPED_SIZE)",
            "const MAX_OBS_SNAPSHOT_JSON_BYTES = 24 * 1024 * 1024",
            "const MAX_OBS_SNAPSHOT_AVATAR_IMAGE_DATA_URL_SIZE = 12 * 1024 * 1024",
            "const OBS_INPUT_FETCH_TIMEOUT_MS = 2000",
            "const controller = new AbortController()",
            "const MAX_AVATAR_IMAGE_EDGE = 4096",
            "const MAX_AVATAR_IMAGE_PIXELS = 16 * 1024 * 1024",
            "function pngU8Dimensions(",
            "function validateAvatarImageSize(",
            "validatePngDataUrl(src, name, MAX_OBS_SNAPSHOT_AVATAR_IMAGE_DATA_URL_SIZE)",
            "assetUrl.origin !== window.location.origin",
            "validateAvatarImageSize(pngU8Dimensions(dataUrlToU8(normalized), name), name)",
            "const applied = await applyObsSnapshot(snapshot)",
            "const requiredKeys = Object.keys(AVATAR_PACKAGE_ASSETS)",
            "Promise.allSettled(requiredKeys.map",
            "const MAX_CHARACTER_PROFILES = 12",
            "navigator?.storage?.estimate?.()",
            "function characterProfileRecordForStorage(record)",
            "const characterDirtyRevision =",
            "if (stillDirty) scheduleActiveCharacterAutosave",
            "request.onblocked = () => failOpen",
            "let drawingAvatarExpressionPreviewTimer = null",
            "cachedPackageBlob: null",
            "function closeObsEventSource(",
            "function handlePageHide(",
            "window.addEventListener(\"pageshow\", restoreResourcesAfterPageShow)",
            "maxDetectFps: 15",
            "defaultDelegate: \"CPU\"",
            "const FACE_TRACKING_PREFERRED_DELEGATE =",
            "FACE_TRACKING_DELEGATE_QUERY === \"GPU\" ? \"GPU\" : FACE_TRACKING_CONFIG.defaultDelegate",
            "const FACE_TRACKING_DETECT_INTERVAL_MS =",
            "st.landmarker = await createLandmarker(\"CPU\")",
            "now - st.lastDetectAttemptAt < FACE_TRACKING_DETECT_INTERVAL_MS",
            "function integrateHairSpringBucket(",
            "let faceRigMetricsCacheFrame = -1",
            "faceRigMetricsCacheFrame === motionFrameId",
        ]:
            self.assertIn(expected, app)

    def test_purupuru_item_layers_are_capped_during_parse(self) -> None:
        app = self.read_text("app.js")
        parse_body = self.js_function_body(app, "async function parsePuruPuruPackageBlob(")

        self.assertIn("const cappedItemLayers = settingsPayload.itemLayers.slice(0, MAX_ITEM_LAYER_COUNT);", parse_body)
        self.assertIn("settingsPayload.itemLayers = cappedItemLayers;", parse_body)
        self.assertIn("hydratedSettingsPayload.itemLayers = cappedItemLayers.map", parse_body)
        self.assertIn("let itemImageBytesTotal = 0;", parse_body)
        self.assertIn("itemImageBytesTotal += itemU8.length;", parse_body)
        self.assertIn("if (itemImageBytesTotal > MAX_PURUPURU_UNZIPPED_SIZE)", parse_body)
        self.assertNotIn("settingsPayload.itemLayers.map((layer", parse_body)

    def test_active_character_id_is_reassigned_before_deleted_active_apply(self) -> None:
        app = self.read_text("app.js")
        delete_body = self.js_function_body(app, "async function deleteCharacterProfile(")

        delete_index = delete_body.index("await deleteCharacterProfileRecord(targetId);")
        active_index = delete_body.index("activeCharacterId = fallbackRecord.id;", delete_index)
        remember_index = delete_body.index("rememberActiveCharacterId(fallbackRecord.id);", active_index)
        apply_index = delete_body.index(
            "await applyCharacterProfileRecord(fallbackRecord, { preserveGlobalRuntime: true, skipActiveUpdate: true });",
            remember_index,
        )
        self.assertLess(delete_index, active_index)
        self.assertLess(active_index, remember_index)
        self.assertLess(remember_index, apply_index)
        self.assertIn("await touchCharacterProfile(fallbackRecord.id);", delete_body)
        self.assertNotIn("await applyCharacterProfileRecord(fallbackRecord, { preserveGlobalRuntime: true });", delete_body)

    def test_muted_text_color_meets_wcag_aa_for_small_text(self) -> None:
        css = self.read_text("styles.css")

        def hex_rgb(value: str) -> tuple[int, int, int]:
            value = value.lstrip("#")
            return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))

        def srgb_to_linear(channel: int) -> float:
            value = channel / 255
            if value <= 0.03928:
                return value / 12.92
            return ((value + 0.055) / 1.055) ** 2.4

        def luminance(rgb: tuple[int, int, int]) -> float:
            red, green, blue = (srgb_to_linear(channel) for channel in rgb)
            return 0.2126 * red + 0.7152 * green + 0.0722 * blue

        def contrast(foreground: tuple[int, int, int], background: tuple[int, int, int]) -> float:
            high, low = sorted([luminance(foreground), luminance(background)], reverse=True)
            return (high + 0.05) / (low + 0.05)

        def blend(foreground: tuple[int, int, int], alpha: float, background: tuple[int, int, int]) -> tuple[int, int, int]:
            return tuple(round(foreground[index] * alpha + background[index] * (1 - alpha)) for index in range(3))

        self.assertIn("--muted: #6f5f50;", css)
        self.assertIn("--muted: rgba(242, 232, 220, 0.7);", css)
        self.assertGreaterEqual(contrast(hex_rgb("#6f5f50"), hex_rgb("#fff8ee")), 4.5)
        dark_muted = blend(hex_rgb("#f2e8dc"), 0.7, hex_rgb("#3a3531"))
        self.assertGreaterEqual(contrast(dark_muted, hex_rgb("#3a3531")), 4.5)

    def test_js_runtime_security_and_package_guards(self) -> None:
        result = subprocess.run(
            ["node", str(ROOT / "tests" / "js_runtime_checks.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_hair_physics_realism_improvements_are_wired(self) -> None:
        app = self.read_text("app.js")
        spring_body = self.js_function_body(app, "function integrateHairSpringBucket(")
        warp_body = self.js_function_body(app, "function hairWarpPoint(")

        # ★5: 毛先ほど減衰比を下げ、ハリのあるオーバーシュートを許容する。
        self.assertIn("const k1 = lerp(190, 100, t) * stiffness", spring_body)
        self.assertIn("const c1 = lerp(24, 9, t) * damping", spring_body)
        self.assertIn("const k2 = lerp(260, 170, t) * stiffness", spring_body)
        self.assertIn("const c2 = lerp(29, 13, t) * damping", spring_body)
        self.assertIn("const kP = lerp(132, 56, t) * stiffness", spring_body)
        self.assertIn("const cP = lerp(21, 6.7, t) * damping", spring_body)

        # ★6: angle/head だけ follow-the-leader 化し、wave は段ごとのターゲットを維持する。
        self.assertIn("const HAIR_CHAIN_FOLLOW = 0.68", app)
        self.assertIn("const prev = options.prev || null", spring_body)
        self.assertIn("const axT = prev ? lerp(targets.axTarget, prev.anglePos, chain) : targets.axTarget", spring_body)
        self.assertIn("const hxT = prev ? lerp(targets.head.x, prev.headPosX, chain) : targets.head.x", spring_body)
        self.assertIn("bucket.anglePos - axT", spring_body)
        self.assertIn("bucket.headPosX - hxT", spring_body)
        self.assertIn("bucket.wavePosX - wave.x", spring_body)
        self.assertIn("bucket.wavePosY - wave.y", spring_body)
        self.assertEqual(app.count("prev: i > 0 ? spring.buckets[i - 1] : null"), 2)

        # ★7/★8: 円弧補正と速度スプレイを最終変位に合成する。
        self.assertIn("const edgeShiftX =", warp_body)
        self.assertIn("const motionDX =", warp_body)
        self.assertIn("const arcLift = clamp((motionDX * motionDX) / (2 * swingLen), 0, 30) * activeMask", warp_body)
        self.assertIn("const splayAmount = clamp(headSpeed, 0, 1.6) * activeMask * activeMask * springAmt", warp_body)
        self.assertIn("p.x += motionDX + splayX", warp_body)
        self.assertIn("p.y += motionDY - arcLift + splayY", warp_body)

        # 推奨デフォルト: demo-avatar と新規/基準値は 40、他デモの差分は維持する。
        self.assertIn("hairSpring: 40", app)
        expected = {
            "assets/demo-avatar/default-settings.json": 40,
            "assets/demo-avatar02/default-settings.json": 50,
            "assets/demo-avatar03/default-settings.json": 100,
        }
        for relative, hair_spring in expected.items():
            payload = json.loads(self.read_text(relative))
            self.assertEqual(payload["state"]["hairSpring"], hair_spring)
            self.assertEqual(payload["baselineSettings"]["state"]["hairSpring"], hair_spring)

    def test_item_layer_deform_follow_is_opt_in(self) -> None:
        app = self.read_text("app.js")
        html = self.read_text("index.html")
        self.assertIn('faceBack: { label: "顔の後ろ・後ろ髪の前", anchor: "character", deformFollow: "backHair" }', app)
        self.assertIn('faceFront: { label: "顔の前・前髪の下", anchor: "character", rigidFollow: "face" }', app)
        self.assertIn('frontHairFront: { label: "前髪の前", anchor: "character", rigidFollow: "frontHair" }', app)
        self.assertIn("deformFollowEnabled: false", app)
        self.assertIn('id="itemDeformFollowEnabled"', html)
        self.assertIn("deformFollowEnabled: Boolean(layer.deformFollowEnabled)", app)
        self.assertIn("deformFollowEnabled: Boolean(layerData?.deformFollowEnabled)", app)
        self.assertIn("function drawCharacterAnchoredItemLayers(slotKey)", app)
        self.assertIn("function itemLayerRigidFollowOffset(layer)", app)
        self.assertIn("function itemLayerRenderedCenter(layer)", app)
        self.assertIn("function itemLayerDeformFollowSpec(layer)", app)
        self.assertIn("function drawDeformedItemLayer(targetCtx, layer, deformSpec)", app)
        self.assertIn("function faceRigidFollowPoint(x, y)", app)
        self.assertIn("function frontHairRigidFollowPoint(x, y)", app)
        self.assertIn('followed = faceRigidFollowPoint(center.x, center.y)', app)
        self.assertIn('followed = frontHairRigidFollowPoint(center.x, center.y)', app)
        self.assertNotIn('followed = hairWarpPoint(center.x, center.y, "front")', app)
        self.assertIn('return { warpFn: (x, y) => hairWarpPoint(x, y, "front"), cols: 14, rows: 10 }', app)
        self.assertIn('return { warpFn: (x, y) => hairWarpPoint(x, y, "back"), cols: 14, rows: 10 }', app)
        self.assertIn("drawItemLayers(ctx, slotKey)", app)
        self.assertIn("const hadDeformFollow = Boolean(layer.deformFollowEnabled)", app)
        self.assertIn("変形連動をOFFにしました", app)
        self.assertNotIn("function itemSlotFollowSpec(slotKey)", app)
        self.assertNotIn("function drawWarpedItemLayers(", app)
        self.assertNotIn("itemLayerRenderCanvases", app)

    def test_item_rigid_follow_strength_is_per_layer_and_excludes_face_back(self) -> None:
        app = self.read_text("app.js")
        html = self.read_text("index.html")
        self.assertIn("followStrength: 100", app)
        self.assertIn("followStrength: { min: 0, max: 200 }", app)
        self.assertIn('id="itemFollowStrength"', html)
        self.assertIn("顔・髪への追従度", html)
        self.assertIn("followStrength: layer.followStrength", app)
        self.assertIn("function itemLayerSupportsRigidFollow(layer)", app)
        self.assertIn('return slot.anchor === "character" && Boolean(slot.rigidFollow)', app)
        self.assertIn("const canRigidFollow = Boolean(activeLayer && itemLayerSupportsRigidFollow(layer))", app)
        self.assertIn("const deformFollowActive = Boolean(layer.deformFollowEnabled && canDeformFollow)", app)
        self.assertIn("!canRigidFollow || deformFollowActive", app)
        self.assertIn("setRangeControlValue(\"itemFollowStrength\", Math.round(layer.followStrength))", app)
        self.assertIn('ui.itemFollowStrength?.addEventListener("input", () => setItemLayerValue("followStrength", Number(ui.itemFollowStrength.value)))', app)
        self.assertIn("function itemLayerFollowStrengthAmount(layer)", app)
        self.assertIn("const value = Number(layer?.followStrength ?? ITEM_LAYER_DEFAULTS.followStrength)", app)
        self.assertIn("x: (followed.x - center.x) * strength", app)
        self.assertIn("y: (followed.y - center.y) * strength", app)
        self.assertIn("followStrength: normalizeItemNumber(", app)
        rigid_body = self.js_function_body(app, "function itemLayerRigidFollowOffset(layer)")
        self.assertIn("if (slot.anchor === \"stage\" || !slot.rigidFollow) return { x: 0, y: 0 }", rigid_body)
        self.assertNotIn("slot.deformFollow", rigid_body)

    def test_item_import_trims_transparent_padding_and_auto_fits_large_images(self) -> None:
        app = self.read_text("app.js")
        self.assertIn("const ITEM_TRIM_ALPHA_THRESHOLD = 1", app)
        self.assertIn("const ITEM_INITIAL_MAX_WIDTH_RATIO = 0.82", app)
        self.assertIn("const ITEM_INITIAL_MAX_HEIGHT_RATIO = 0.82", app)
        self.assertIn("function trimTransparentItemImage(image, src, name = \"PNGアイテム\")", app)
        self.assertIn('canvas.getContext("2d", { willReadFrequently: true })', app)
        self.assertIn("ctx.getImageData(0, 0, width, height).data", app)
        self.assertIn("if (alpha <= ITEM_TRIM_ALPHA_THRESHOLD) continue", app)
        self.assertIn("trimmedCtx.drawImage(canvas, minX, minY, cropW, cropH, 0, 0, cropW, cropH)", app)
        self.assertIn("const trimmedImage = await loadItemImageFromSrc(trimmedSrc, name)", app)
        self.assertIn("const optimized = await trimTransparentItemImage(image, src, file.name)", app)
        self.assertIn("function initialItemScaleForImage(image)", app)
        self.assertIn("const maxW = CROP.w * ITEM_INITIAL_MAX_WIDTH_RATIO", app)
        self.assertIn("const maxH = CROP.h * ITEM_INITIAL_MAX_HEIGHT_RATIO", app)
        self.assertIn("return Math.round(clamp(fit * ITEM_LAYER_DEFAULTS.scale, ITEM_LAYER_LIMITS.scale.min, ITEM_LAYER_DEFAULTS.scale))", app)
        self.assertIn("layer.scale = initialItemScaleForImage(layer.image)", app)
        self.assertIn("透明余白と初期サイズを自動調整しました", app)
        revive_body = self.js_function_body(app, "async function reviveItemLayer(")
        self.assertNotIn("trimTransparentItemImage", revive_body)

    def test_saved_items_and_obs_snapshots_stay_loadable(self) -> None:
        app = self.read_text("app.js")
        # 描き直したアイテムが 3MB を越える時は、元の PNG を使う（書き出した .purupuru が読めなくなるため）。
        trim_body = self.js_function_body(app, "async function trimTransparentItemImage(")
        fits_check = "if (!trimmedItemFitsImportLimit(trimmedSrc)) return { image, src, trimmed: false };"
        self.assertIn(fits_check, trim_body)
        self.assertLess(trim_body.index(fits_check), trim_body.index("await loadItemImageFromSrc(trimmedSrc, name)"))
        # 以前の版が書き出した大きめのアイテムも、パッケージから読める。
        parse_body = self.js_function_body(app, "async function parsePuruPuruPackageBlob(")
        self.assertIn("validateItemImageU8(itemU8, itemPath, MAX_PACKAGE_ITEM_IMAGE_FILE_SIZE)", parse_body)
        # OBS 側は 1 枚 12MB まで受け付け、編集画面は送る前に同じ決まりで確かめる。
        load_body = self.js_function_body(app, "async function loadObsSnapshotIfAvailable(")
        self.assertIn(
            "sanitizeImportedJsonValue(await response.json(), 0, null, MAX_OBS_SNAPSHOT_DATA_URL_SIZE)",
            load_body,
        )
        push_body = self.js_function_body(app, "async function pushObsSnapshot(")
        self.assertLess(push_body.index("assertObsSnapshotLoadable(snapshot);"), push_body.index('fetch("/api/obs/snapshot"'))

    def test_hair_visibility_toggle_hides_original_hair_only(self) -> None:
        app = self.read_text("app.js")
        html = self.read_text("index.html")
        self.assertIn('id="hairVisible"', html)
        self.assertIn("髪を表示", html)
        self.assertIn('hair: ["hairVisible", "hairWarp", "hairSpring", "hairBundleStrength"]', app)
        self.assertIn("hairVisible: true", app)
        self.assertIn('hairVisible: document.querySelector("#hairVisible")', app)
        self.assertIn("if (ui.hairVisible) ui.hairVisible.checked = Boolean(state.hairVisible)", app)
        self.assertIn("state.hairVisible = ui.hairVisible.checked", app)
        self.assertIn('updateChangedBadgeForControl("hairVisible")', app)
        self.assertRegex(app, r"function drawBackHairLayer\(\) \{\s+if \(!state\.hairVisible\) return;")
        self.assertRegex(app, r"function drawFrontHairLayer\(\) \{\s+if \(!state\.hairVisible\) return;")
        self.assertRegex(app, r"function drawFrontHairCastShadow\(\) \{[\s\S]*?if \(!state\.hairVisible\) return;")
        spec_body = self.js_function_body(app, "function itemLayerDeformFollowSpec(layer)")
        self.assertNotIn("hairVisible", spec_body)

    def test_range_outputs_are_associated_with_inputs(self) -> None:
        html = self.read_text("index.html")
        matches = re.findall(r'<input id="([^"]+)" type="range"[^>]*>\s*<output for="([^"]+)"', html)
        self.assertGreater(len(matches), 30)
        for input_id, output_for in matches:
            self.assertEqual(output_for, input_id)

    def test_mouth_crossfade_and_audio_meter_thresholds_are_wired(self) -> None:
        app = self.read_text("app.js")
        html = self.read_text("index.html")
        css = self.read_text("styles.css")

        self.assertIn('id="audioMeter" class="meter"', html)
        self.assertIn('id="meterHalfLine"', html)
        self.assertIn('id="meterFullLine"', html)
        self.assertIn('id="mouthCrossfadeMs"', html)
        self.assertIn('output for="mouthCrossfadeMs">0ms</output>', html)
        for settings_path in [
            "assets/demo-avatar/default-settings.json",
            "assets/demo-avatar02/default-settings.json",
            "assets/demo-avatar03/default-settings.json",
        ]:
            settings = json.loads(self.read_text(settings_path))
            self.assertEqual(settings["state"]["mouthCrossfadeMs"], 0)
            self.assertEqual(settings["baselineSettings"]["state"]["mouthCrossfadeMs"], 0)
        self.assertIn(".meter-threshold-half", css)
        self.assertIn(".meter-threshold-full", css)
        self.assertIn("top: 0;", css)
        self.assertIn("bottom: 0;", css)

        for fragment in [
            "const MOUTH_CROSSFADE_DEFAULT_MS = 0",
            "const MOUTH_CROSSFADE_MAX_MS = 160",
            "const AUDIO_METER_MAX_LEVEL = 0.45",
            "mouthCrossfadeMs: MOUTH_CROSSFADE_DEFAULT_MS",
            'mouth: ["micGain", "mouthHalf", "mouthFull", "mouthRelease", "mouthCrossfadeMs", "pyokoStrength"]',
            'bindRange("mouthCrossfadeMs", "mouthCrossfadeMs", "ms")',
            "function expressionKeyForMouth(",
            "function mouthCrossfadeDurationMs(",
            "function drawMouthBlendedExpression(",
            "function mouthThresholdLevels(",
            "function updateAudioMeterVisuals(",
            "startMouthCrossfade(nextMouth, nowMs)",
            "resetMouthBlendState()",
        ]:
            self.assertIn(fragment, app)

        blend_body = self.js_function_body(app, "function drawMouthBlendedExpression(")
        self.assertIn("const durationMs = mouthCrossfadeDurationMs()", blend_body)
        self.assertIn("durationMs <= 0", blend_body)
        self.assertIn("/ durationMs", blend_body)
        self.assertIn("targetCtx.globalAlpha = prevAlpha;", blend_body)
        self.assertIn("targetCtx.globalAlpha = prevAlpha * blendT;", blend_body)
        self.assertNotIn("prevAlpha * (1 - blendT)", blend_body)
        self.assertNotIn("MOUTH_CROSSFADE_MS", blend_body)

        thresholds_body = self.js_function_body(app, "function mouthResponseConfig(")
        self.assertIn("const range = Math.max(0.01, full - mouthFloor)", thresholds_body)

        face_body = self.js_function_body(app, "function drawFaceAndHighlightLayer(")
        shadow_body = self.js_function_body(app, "function drawFrontHairShadowReceiverMask(")
        self.assertIn("drawMouthBlendedExpression(charCtx, faceSpec)", face_body)
        self.assertIn("drawMouthBlendedExpression(frontHairShadowReceiverCtx, faceSpec)", shadow_body)

    def test_character_profile_switcher_mvp_is_wired(self) -> None:
        html = self.read_text("index.html")
        css = self.read_text("styles.css")
        app = self.read_text("app.js")

        for fragment in [
            'id="characterSwitcher"',
            'id="characterSwitcherButton"',
            'id="characterList"',
            'id="addCharacterFileInput"',
            'id="duplicateCharacterButton"',
            "このキャラを置き換え",
        ]:
            self.assertIn(fragment, html)

        self.assertIn("body.obs-mode .character-switcher", css)

        for fragment in [
            'const ACTIVE_CHARACTER_STORAGE_KEY = "purupuru-pngtuber-active-character-id-v1"',
            'const CHARACTER_DB_NAME = "purupuru-pngtuber-character-library-v1"',
            "async function parsePuruPuruPackageBlob(",
            "async function applyParsedPuruPuruPackage(",
            "async function buildCharacterProfileRecordFromCurrentApp(",
            "async function initializeCharacterLibraryAfterAssetsReady(",
            "async function avatarImageBlobsSignature(",
            "async function buildAvatarCompositeThumbnailDataUrl(",
            "async function refreshDefaultCharacterProfileItems(",
            "function assetMapForCharacterProfile(",
            "async function refreshAssetBackedCharacterProfileAssets(",
            "const AVATAR_ASSET_THUMBNAIL_VERSION = \"composite-v1\"",
            "const DEMO_AVATAR_DEFAULT_SETTINGS_MIGRATION_VERSION = \"github-main-2026-07-03\"",
            "function sourceMapIncludesPath(",
            "function managedDemoAvatarSourceKindForProfile(",
            "function managedDefaultSettingsVersionForSourceKind(",
            "function managedDefaultSettingsVersionForCharacterProfile(",
            "assetSignature",
            "thumbnailVersion",
            "defaultItemsSignature",
            "defaultSettingsSignature",
            "defaultSettingsMigrationVersion",
            "function settingsPayloadSignature(",
            "async function refreshDefaultCharacterProfileSettings(",
            "async function switchCharacterProfile(",
            "async function flushActiveCharacterAutosave(",
            "async function duplicateActiveCharacterProfile(",
            "async function addCharacterProfileFromFile(",
        ]:
            self.assertIn(fragment, app)

        load_body = self.js_function_body(app, "async function loadPuruPuruPackageFromFile(")
        self.assertIn("parsePuruPuruPackageBlob(file, file.name)", load_body)
        self.assertIn("applyParsedPuruPuruPackage(parsed", load_body)
        self.assertIn("tryRememberAllSettingsPayload(buildAllSettingsPayload({ includeItemImages: false }))", load_body)

        self.assertIn("const defaultSettingsMigrationVersion = settingsUrl ? managedDefaultSettingsVersionForSourceKind(sourceKind) : null;", app)
        self.assertIn('if (sourceMapIncludesPath(assetMap, "assets/demo-avatar03/")) return DEMO_AVATAR03_SOURCE_KIND;', app)
        self.assertIn("kind: managedSourceKind || record.source?.kind || \"asset\"", app)
        self.assertIn("managedDemoAvatarSourceKindForProfile(profile) === DEMO_AVATAR03_SOURCE_KIND", app)
        refresh_settings_body = self.js_function_body(app, "async function refreshDefaultCharacterProfileSettings(")
        self.assertIn("managedDefaultSettingsVersionForCharacterProfile(record)", refresh_settings_body)
        self.assertIn("record.source?.defaultSettingsMigrationVersion === defaultSettingsMigrationVersion", refresh_settings_body)
        self.assertIn("defaultSettingsRefresh?.defaultSettingsMigrationVersion", app)

        flush_body = self.js_function_body(app, "async function flushActiveCharacterAutosave(")
        self.assertNotIn("buildPuruPuruPackagePayload", flush_body)

    def test_button_changes_mark_character_unsaved(self) -> None:
        app = self.read_text("app.js")
        # キャラに保存される値を変えるボタンは、未保存の印を付けて自動保存を走らせる。
        for expected in [
            'markActiveCharacterDirtyUnlessUnchanged(autoPlaceHighlightPoints(), "highlight-auto-place")',
            'markActiveCharacterDirtyUnlessUnchanged(autoDetectFaceDepthAnchors(), "face-depth-auto")',
            'markActiveCharacterDirtyUnlessUnchanged(autoDetectNeckPivot(), "neck-pivot-auto")',
            'markActiveCharacterDirtyUnlessUnchanged(resetHairBundleTemplate(), "hair-bundle-template")',
            'markActiveCharacterDirty("settings", "eye-auto")',
            'markActiveCharacterDirty("settings", "warp-reset-key")',
            'markActiveCharacterDirtyUnlessUnchanged(loadSavedDeformers(), "warp-load")',
            'markActiveCharacterDirty("settings", "warp-reset-all")',
            'markActiveCharacterDirtyUnlessUnchanged(restoreAdjustSnapshot(), "restore-snapshot")',
        ]:
            self.assertIn(expected, app)
        self.assertEqual(app.count('markActiveCharacterDirty("settings", "wizard-view")'), 4)
        helper_body = self.js_function_body(app, "function markActiveCharacterDirtyUnlessUnchanged(")
        self.assertIn("if (result === false) return;", helper_body)
        restore_body = self.js_function_body(app, "function restoreAdjustSnapshot(")
        self.assertIn("return false;", restore_body)
        self.assertIn("return true;", restore_body)
        # .purupuru のサムネイルは、読み込みの上限に収まる縮小版にする。
        # ステージは、最初に待つ前に写し取る（待った後に撮ると、途中で切り替えた先のキャラが写る）。
        package_body = self.js_function_body(app, "async function buildPuruPuruPackagePayload(")
        self.assertIn("captureCharacterThumbnailDataUrl()", package_body)
        self.assertLess(package_body.index("captureCharacterThumbnailDataUrl()"), package_body.index("await "))
        self.assertIn("await thumbnailPromise", package_body)
        self.assertNotIn("canvas.toBlob(", package_body)

    def test_hidden_editor_keeps_sending_obs_input(self) -> None:
        app = self.read_text("app.js")
        html = self.read_text("index.html")
        server = self.read_text("scripts/run_local_server.py")
        # 非表示の間は rAF が止まる。入力（向き・追従・声）と送信を描画から切り出し、Worker のタイマーで回す。
        tick_body = self.js_function_body(app, "function tick(")
        self.assertIn("advanceInputFrame(timestamp, delta);", tick_body)
        self.assertNotIn("publishObsInput(", tick_body)
        self.assertLess(tick_body.index("render();\n        return;"), tick_body.index("advanceInputFrame(timestamp, delta);"))
        input_body = self.js_function_body(app, "function advanceInputFrame(")
        for fragment in ["updateIdleMotionTarget(timestamp)", "updateVoice(timestamp, delta)", "publishObsInput(timestamp)"]:
            self.assertIn(fragment, input_body)
        # 表示の切り替わり・OBS 連携の切り替え・ページの終了と復帰で、止め忘れ・始め忘れがないこと。
        self.assertIn("syncHiddenInputPump();", self.js_function_body(app, "function resetFrameTimingOnResume("))
        self.assertIn("syncHiddenInputPump();", self.js_function_body(app, "function setObsPublishEnabled("))
        self.assertIn("syncHiddenInputPump();", self.js_function_body(app, "function restoreGlobalRuntimeSettings("))
        self.assertIn("syncHiddenInputPump();", self.js_function_body(app, "function restoreResourcesAfterPageShow("))
        self.assertIn("stopHiddenInputPump();", self.js_function_body(app, "function shutdownResources("))
        # 顔の検出も rAF で回るため、1 回分を非表示の間に呼べるようにする。
        self.assertIn("detectStep();", self.js_function_body(app, "function detectLoop("))
        self.assertIn("detectOnce: detectStep,", app)
        self.assertIn("faceTracker?.detectOnce?.();", self.js_function_body(app, "function hiddenInputPumpTick("))
        # Blob URL の Worker を使うため、CSP（ページとサーバーの両方）で blob: の Worker を許す。
        meta_match = re.search(r'http-equiv="Content-Security-Policy"\s+content="([^"]+)"', html, re.S)
        self.assertIsNotNone(meta_match)
        self.assertEqual(self.csp_directive_map(meta_match.group(1))["worker-src"], "worker-src 'self' blob:")
        server_csp = self.python_string_constant(server, "CONTENT_SECURITY_POLICY")
        self.assertEqual(self.csp_directive_map(server_csp)["worker-src"], "worker-src 'self' blob:")

    def test_character_replace_and_export_wait_for_library(self) -> None:
        app = self.read_text("app.js")
        # キャラ管理の準備が終わるまで（成功でも失敗でも、素材を読めなかった時も）置き換え・書き出しを断る。
        init_body = self.js_function_body(app, "async function initializeCharacterLibraryAfterAssetsReady(")
        self.assertIn("} finally {", init_body)
        self.assertIn("characterLibraryInitPending = false;", init_body[init_body.index("} finally {"):])
        startup = app[app.rindex("  loadAssets()"):]
        self.assertIn("characterLibraryInitPending = false;", startup[startup.index(".catch((error) => {"):])
        # 置き換えのボタンは、確認を出す前に断る（読み込みの関数の中でも、もう一度確かめる）。
        button_start = app.index('ui.loadPuruPuruButton?.addEventListener("click"')
        button_handler = app[button_start:app.index("loadAllSettings();", button_start)]
        self.assertLess(button_handler.index("characterRuntimeBusyReason()"), button_handler.index("window.confirm("))
        for signature in [
            "async function loadPuruPuruPackageFromFile(",
            "async function savePuruPuruPackage(",
            "async function pushObsSnapshot(",
        ]:
            self.assertIn("characterRuntimeBusyReason()", self.js_function_body(app, signature), signature)
        # 読み込みの間に来た自動保存は保存せずに戻るので、読み込みが終わったら（失敗でも）かけ直す。
        load_body = self.js_function_body(app, "async function loadPuruPuruPackageFromFile(")
        load_finally = load_body[load_body.index("} finally {"):]
        self.assertLess(
            load_finally.index("characterPackageLoadActive = false;"),
            load_finally.index('if (activeCharacterHasPendingSave()) scheduleActiveCharacterAutosave("purupuru-load-finished");'),
        )
        # 切り替えは、今のキャラを保存できた時だけ進める。
        switch_body = self.js_function_body(app, "async function switchCharacterProfile(")
        self.assertIn("if (previousId && !saved) {", switch_body)
        self.assertLess(switch_body.index("if (previousId && !saved) {"), switch_body.index("applyCharacterProfileRecord(nextRecord"))

    def test_drawing_avatar_feature_is_wired(self) -> None:
        html = self.read_text("index.html")
        css = self.read_text("styles.css")
        app = self.read_text("app.js")

        for fragment in [
            'id="drawingAvatarStartButton"',
            'id="drawingAvatarMenuButton"',
            'id="drawingAvatarPanel"',
            'id="drawingAvatarCanvasFrame"',
            'id="drawingAvatarCanvas"',
            'id="drawingAvatarOverlay"',
            'id="drawingAvatarExpressionPreviewList"',
            'id="drawingAvatarLayerList"',
            'id="drawingAvatarAddItemButton"',
            'id="drawingAvatarImportImageButton"',
            'id="drawingAvatarImageFileInput"',
            'id="drawingAvatarImageRemoveButton"',
            'id="drawingAvatarImageList"',
            'id="drawingAvatarImageReadout"',
            'id="drawingAvatarImageTransformControls"',
            'id="drawingAvatarImageX"',
            'id="drawingAvatarImageY"',
            'id="drawingAvatarImageScale"',
            'id="drawingAvatarImageCenterButton"',
            'id="drawingAvatarBrushButton"',
            'id="drawingAvatarEraserButton"',
            'id="drawingAvatarBrushSize"',
            'id="drawingAvatarBrushSoftness"',
            'id="drawingAvatarBrushStabilization"',
            'id="drawingAvatarPressureEnabled"',
            'id="drawingAvatarColorInput"',
            'id="drawingAvatarUndoButton"',
            'id="drawingAvatarRedoButton"',
            'id="drawingAvatarClearButton"',
            'id="drawingAvatarOnionSkin"',
            'id="drawingAvatarFinishButton"',
            'id="drawingAvatarCancelButton"',
            'id="drawingAvatarStatus"',
            'id="drawingAvatarZoomOutButton"',
            'id="drawingAvatarZoomLabelButton"',
            'id="drawingAvatarZoomInButton"',
            'id="drawingAvatarZoomFitButton"',
        ]:
            self.assertIn(fragment, html)

        # Every drawing UI id referenced by app.js must exist in index.html.
        for element_id in set(re.findall(r'document\.querySelector\("#(drawingAvatar[A-Za-z]+)"\)', app)):
            self.assertIn(f'id="{element_id}"', html, element_id)

        self.assertIn("body.obs-mode .drawing-avatar-panel", css)
        self.assertIn(".drawing-avatar-canvas-frame", css)
        self.assertIn(".drawing-expression-preview-list", css)
        self.assertIn(".drawing-image-list-button", css)
        self.assertIn("#drawingAvatarCanvasFrame[data-mode=\"pan\"]", css)
        self.assertIn("作画領域は常に左カラム", css)
        self.assertIn("overflow-x: auto;", css)
        self.assertIn("flex: 1 0 clamp(360px, calc(100vw - 360px), 640px);", css)
        self.assertIn('id="drawingAvatarImageFileInput" type="file" accept="image/png,.png" multiple', html)

        for fragment in [
            'const DRAWN_AVATAR_SOURCE_KIND = "drawn-avatar"',
            "const DRAWING_AVATAR_CANVAS_WIDTH = 1024",
            "const DRAWING_AVATAR_CANVAS_HEIGHT = 1536",
            "const DRAWING_AVATAR_MAX_HISTORY = 30",
            "const DRAWING_AVATAR_EYE_LAYER_KEYS",
            "const STANDARD_AVATAR_RIG_STATE",
            "function applyStandardAvatarRigBaseline(",
            "function createDrawingAvatarSession(",
            "function ensureDrawingAvatarImportedImages(",
            "function drawingAvatarActiveImportedImage(",
            "async function importDrawingAvatarImagesToActiveLayer(",
            "importedImages: ensureDrawingAvatarImportedImages(layer).map",
            "function resizeDrawingAvatarViewport(",
            "function zoomDrawingAvatarAt(",
            "function drawDrawingAvatarOverlay(",
            "function renderDrawingAvatarExpressionPreviews(",
            "function drawingAvatarStrokeWidth(",
            "async function buildDrawnAvatarImages(",
            "async function buildDrawnAvatarItemLayerDrafts(",
            "async function buildDrawnAvatarCharacterProfileRecord(",
            "async function finishDrawingAvatarCreation(",
            "function bindDrawingAvatarControls(",
        ]:
            self.assertIn(fragment, app)

        # All six expression combinations must be generated from face base + eyes + mouth layers.
        for combo_key in [
            "eyesOpenMouthClosed",
            "eyesOpenMouthHalf",
            "eyesOpenMouthOpen",
            "eyesClosedMouthClosed",
            "eyesClosedMouthHalf",
            "eyesClosedMouthOpen",
        ]:
            self.assertIn(f'key: "{combo_key}"', app)

        # Mute is a preview-only toggle: exporting composed faces must not consult the muted flag.
        compose_body = self.js_function_body(app, "function drawingAvatarComposeFaceCanvas(")
        self.assertNotIn("muted", compose_body)
        build_images_body = self.js_function_body(app, "async function buildDrawnAvatarImages(")
        self.assertNotIn("muted", build_images_body)
        validate_body = self.js_function_body(app, "function validateDrawingAvatarExpressionLayers(")
        self.assertIn('const DRAWING_AVATAR_REQUIRED_EXPRESSION_LAYER_KEYS = [\n    "faceBase",\n  ];', app)
        self.assertIn("if (!inkByKey[leftKey] || !inkByKey[rightKey]) continue;", validate_body)
        self.assertNotIn("口パクを3段階で動かすため", validate_body)

        # Finishing must register a new character profile and hand off to the existing wizard.
        finish_body = self.js_function_body(app, "async function finishDrawingAvatarCreation(")
        self.assertIn("prepareDrawingAvatarFinishInteractionState()", finish_body)
        self.assertIn("putCharacterProfile(record)", finish_body)
        self.assertIn("switchCharacterProfile(record.id)", finish_body)
        self.assertIn("startCharacterWizard()", finish_body)

        record_body = self.js_function_body(app, "async function buildDrawnAvatarCharacterProfileRecord(")
        self.assertIn("DRAWN_AVATAR_SOURCE_KIND", record_body)
        self.assertIn("collectItemImageBlobsFromSettingsPayload", record_body)
        self.assertIn("applyStandardAvatarRigBaseline(settingsPayload)", record_body)
        self.assertIn("frontHairShadowEnabled: false", record_body)
        self.assertIn("hairTintEnabled: false", record_body)
        self.assertIn("hairTintLightness: 0", record_body)
        self.assertIn('hairColor: "#2C292C"', record_body)
        update_drawn_body = self.js_function_body(app, "function buildDrawnAvatarSettingsPayloadForUpdate(")
        self.assertIn("frontHairShadowEnabled: false", update_drawn_body)

    def test_drawing_avatar_flood_fill_guards_near_replacement_pixels(self) -> None:
        cases = [
            {
                "relative": "app.js",
                "fill_signature": "function drawingAvatarFloodFill(",
                "replacement_name": "replacement",
            },
            {
                "relative": "standalone_drawing_avatar_export/standalone-drawing-avatar.js",
                "fill_signature": "function flood(",
                "replacement_name": "rep",
            },
        ]
        changed_increment_pattern = re.compile(r"(?:changed\s*\+=\s*1|changed\s*\+\+|\+\+changed)")

        for case in cases:
            relative = case["relative"]
            source = self.read_text(relative)
            fill_body = self.js_function_body(source, case["fill_signature"])
            replacement_name = case["replacement_name"]
            replacement_word = rf"\b{re.escape(replacement_name)}\b"

            with self.subTest(relative=relative):
                # Flood fill must remember visited pixels so near-replacement colors cannot loop or be counted twice.
                self.assertRegex(fill_body, r"\bvisited\b\s*=\s*new\s+Uint8Array\s*\(", relative)
                self.assertGreaterEqual(len(re.findall(r"\bvisited\s*\[", fill_body)), 2, relative)

                # Near-transparent / feathered edge matching must be replacement-aware.
                replacement_matcher = re.search(
                    rf"function\s+\w*replacement\w*match(?:es)?\s*\([^)]*{replacement_word}[^)]*\)\s*"
                    r"\{(?P<body>[^{}]*)\}",
                    source,
                    re.I | re.S,
                )
                self.assertIsNotNone(replacement_matcher, relative)
                self.assertRegex(replacement_matcher.group("body"), replacement_word, relative)
                self.assertRegex(replacement_matcher.group("body"), r"\b(?:alpha|a)\b", relative)
                self.assertRegex(fill_body, rf"\b\w*(?:Match|Matches)\s*\([^)]*{replacement_word}", relative)

                # Do not skip filling merely because the target is only approximately the chosen replacement.
                pre_queue = re.split(r"\bconst\s+(?:queue|q)\b", fill_body, maxsplit=1)[0]
                compact_pre_queue = re.sub(r"\s+", "", pre_queue)
                self.assertNotIn("target.every", compact_pre_queue, relative)
                self.assertNotRegex(
                    compact_pre_queue,
                    rf"target\[[0-3]\].*{re.escape(replacement_name)}\[[0-3]\].*returnfalse",
                    relative,
                )

                # changed should count exact pixel writes, not every pixel that was reached by tolerance.
                queue_split = re.split(r"\bconst\s+(?:queue|q)\b", fill_body, maxsplit=1)
                self.assertEqual(len(queue_split), 2, relative)
                fill_loop_body = queue_split[1]
                changed_increments = list(changed_increment_pattern.finditer(fill_loop_body))
                self.assertTrue(changed_increments, relative)
                guarded_changed_pattern = re.compile(
                    rf"if\s*\((?=[^;{{}}]*{replacement_word})"
                    r"(?=[^;{}]*(?:[Cc]hange|[Ss]ame|[Ee]qual|={2,3}|!={1,2}|Math\.abs))"
                    r"[^;{}]*\)\s*\{",
                    re.S,
                )
                for increment in changed_increments:
                    increment_context = fill_loop_body[max(0, increment.start() - 500):increment.start()]
                    self.assertRegex(increment_context, guarded_changed_pattern, relative)

    def test_drawing_brush_size_matches_slider_range(self) -> None:
        # ショートカット [ ] や読み込みで、スライダー（min 2・max 160）の外へ出さない（数字だけが 400px になっていた）。
        app = self.read_text("app.js")
        standalone = self.read_text("standalone_drawing_avatar_export/standalone-drawing-avatar.js")
        self.assertIn('<input id="drawingAvatarBrushSize" type="range" min="2" max="160"', self.read_text("index.html"))
        self.assertIn(
            '<input id="brushSize" type="range" min="2" max="160"',
            self.read_text("standalone_drawing_avatar_export/standalone-drawing-avatar.html"),
        )
        self.assertIn("const DRAWING_AVATAR_BRUSH_SIZE_MIN = 2;", app)
        self.assertIn("const DRAWING_AVATAR_BRUSH_SIZE_MAX = 160;", app)
        self.assertIn("const BRUSH_SIZE_MIN = 2;", standalone)
        self.assertIn("const BRUSH_SIZE_MAX = 160;", standalone)
        self.assertIn("Math.min(DRAWING_AVATAR_BRUSH_SIZE_MAX, Math.round(session.brushSize * 1.18) + 1)", app)
        self.assertIn("Math.min(BRUSH_SIZE_MAX, Math.round(app.size * 1.18) + 1)", standalone)
        self.assertNotIn("Math.min(400", app)
        self.assertNotIn("Math.min(400", standalone)

    def test_standalone_drawing_avatar_import_limits_and_url_cleanup_are_wired(self) -> None:
        standalone = self.read_text("standalone_drawing_avatar_export/standalone-drawing-avatar.js")
        self.assertIn("const MAX_PROJECT_LAYERS = FIXED.length + MAX_ITEMS", standalone)
        self.assertIn("const MAX_IMPORTED_IMAGES_PER_LAYER = 16", standalone)
        self.assertIn("let outputObjectUrls = []", standalone)
        self.assertIn("function revokeOutputObjectUrls()", standalone)
        self.assertIn("for (const url of outputObjectUrls) URL.revokeObjectURL(url)", standalone)
        self.assertIn("const MAX_LOADABLE_IMAGES_PER_LAYER = 64", standalone)
        self.assertIn("const MAX_PROJECT_FILE_SIZE = 64 * 1024 * 1024", standalone)
        limit_body = self.js_function_body(standalone, "function projectImageLimitError(")
        self.assertIn("if (layers.length > MAX_PROJECT_LAYERS)", limit_body)
        self.assertIn("if (count > MAX_LOADABLE_IMAGES_PER_LAYER)", limit_body)
        self.assertIn("if (total > MAX_LOADABLE_IMAGES_TOTAL)", limit_body)
        import_body = self.js_function_body(standalone, "async function importPng(")
        self.assertIn("importedImageLimitMessage(ensureImportedList(l).length, fileList.length)", import_body)
        save_body = self.js_function_body(standalone, "function saveProject(")
        self.assertIn("const saveError = projectSaveError(project, blob.size);", save_body)
        self.assertLess(save_body.index("projectSaveError("), save_body.index("dirty = false"))
        sanitize_body = self.js_function_body(standalone, "function sanitizeProjectJson(")
        self.assertIn("value.startsWith(PNG_DATA_URL_PREFIX)", sanitize_body)
        show_outputs_body = self.js_function_body(standalone, "function showOutputs(")
        self.assertIn("revokeOutputObjectUrls()", show_outputs_body)
        self.assertIn("outputObjectUrls = outs.map((o) => o.url)", show_outputs_body)
        restore_body = self.js_function_body(standalone, "async function restore(")
        self.assertIn("revokeOutputObjectUrls()", restore_body)
        self.assertIn("const limitError = projectImageLimitError(project);", restore_body)
        down_body = self.js_function_body(standalone, "function down(")
        self.assertIn("const before = snapshot(l);", down_body)
        self.assertIn("if (!flood(l, p))", down_body)
        self.assertIn("app.undo.push({ id: l.id, image: before });", down_body)

    def test_character_wizard_incremental_points_and_grouped_hair_steps_are_wired(self) -> None:
        app = self.read_text("app.js")
        html = self.read_text("index.html")

        steps_match = re.search(r"const CHARACTER_WIZARD_STEPS = \[(.*?)\];", app, re.S)
        self.assertIsNotNone(steps_match)
        self.assertEqual(
            re.findall(r'"([^"]+)"', steps_match.group(1)),
            [
                "faceCenter",
                "leftEye",
                "rightEye",
                "nose",
                "mouth",
                "chin",
                "neckPivot",
                "hairFront",
                "hairSide",
                "hairBack",
                "finish",
            ],
        )
        self.assertIn('<span id="characterWizardStepText" class="character-wizard-step">1 / 11</span>', html)

        for key, group, title in [
            ("hairFront", "front", "前髪の髪束ラインを確認"),
            ("hairSide", "side", "横髪の髪束ラインを確認"),
            ("hairBack", "back", "後ろ髪の髪束ラインを確認"),
        ]:
            self.assertIn(f"{key}: {{", app)
            self.assertIn(f'title: "{title}"', app)
            self.assertIn(f'hairGroup: "{group}"', app)
        self.assertNotIn("hairBundles: {\n      label:", app)

        hair_defs_match = re.search(r"const HAIR_BUNDLE_DEFS = \[(.*?)\];", app, re.S)
        self.assertIsNotNone(hair_defs_match)
        self.assertEqual(
            Counter(re.findall(r'group: "(front|side|back)"', hair_defs_match.group(1))),
            Counter({"front": 3, "side": 2, "back": 3}),
        )
        visible_defs_body = self.js_function_body(app, "function visibleHairBundleDefs(")
        self.assertIn("HAIR_BUNDLE_DEFS.filter((def) => def.group === focus)", visible_defs_body)
        hair_draw_body = self.js_function_body(app, "function drawHairBundleSetupOverlay(")
        hair_hit_body = self.js_function_body(app, "function findHairBundleSetupPoint(")
        for body in [hair_draw_body, hair_hit_body]:
            self.assertIn("for (const def of visibleHairBundleDefs())", body)

        draft_body = self.js_function_body(app, "function createCharacterWizardDraft(")
        for fragment in [
            "faceCenter: null",
            "leftEye: null",
            "rightEye: null",
            "nose: null",
            "mouth: null",
            "chin: null",
            "neckPivot: null",
        ]:
            self.assertIn(fragment, draft_body)
        self.assertNotIn("cloneRigPoint(currentFaceCenter())", draft_body)
        self.assertNotIn("cloneRigPoint(currentNeckPivot())", draft_body)
        self.assertIn("hairBundles: cloneHairBundleRig(currentHairBundleRig())", draft_body)

        current_point_body = self.js_function_body(app, "function characterWizardCurrentPointForStep(")
        self.assertIn('if (stepKey === "faceCenter") return normalizeFaceCenter(currentFaceCenter());', current_point_body)
        self.assertIn('if (stepKey === "neckPivot") return normalizeFaceCenter(currentNeckPivot());', current_point_body)
        self.assertIn('["leftEye", "rightEye", "nose", "mouth", "chin"].includes(stepKey)', current_point_body)
        self.assertIn("return normalizeFaceCenter(anchors?.[stepKey]);", current_point_body)

        display_point_body = self.js_function_body(app, "function characterWizardDisplayPointForStep(")
        self.assertIn("return characterWizardPointForStep(stepKey) || characterWizardCurrentPointForStep(stepKey);", display_point_body)

        self.assertIn("function characterWizardHairGroup(", app)
        self.assertIn("function resetHairBundleGroupToDefault(", app)
        reset_group_body = self.js_function_body(app, "function resetHairBundleGroupToDefault(")
        self.assertIn("if (def.group === group) next[def.key] = defaults[def.key];", reset_group_body)

        sync_body = self.js_function_body(app, "function syncCharacterWizardHairStep(")
        self.assertIn("const hairGroup = characterWizardHairGroup(stepKey);", sync_body)
        self.assertIn("hairBundleFocus = hairGroup;", sync_body)
        self.assertIn("ui.hairBundleFocusSelect.value = hairGroup", sync_body)
        self.assertNotIn('stepKey === "hairBundles"', sync_body)

        controls_body = self.js_function_body(app, "function updateCharacterWizardSetupControls(")
        self.assertIn("ui.hairBundleFocusSelect.disabled = disabled", controls_body)

        for signature in [
            "function autoFillCharacterWizardStep(",
            "function retryCharacterWizardStep(",
        ]:
            body = self.js_function_body(app, signature)
            self.assertIn("resetHairBundleGroupToDefault(currentHairBundleRig(), hairGroup)", body)
            self.assertNotIn("characterWizard.draft.hairBundles = defaultHairBundleRig();", body)

        move_body = self.js_function_body(app, "function moveCharacterWizardStep(")
        complete_body = self.js_function_body(app, "function completeCharacterWizardStep(")
        draw_body = self.js_function_body(app, "function drawCharacterWizardOverlay(")
        pointer_body = self.js_function_body(app, "function handleCharacterWizardPointerDown(")
        for body in [move_body, complete_body, draw_body, pointer_body]:
            self.assertIn("characterWizardHairGroup", body)
            self.assertNotIn('stepKey === "hairBundles"', body)
        ui_body = self.js_function_body(app, "function updateCharacterWizardUi(")
        self.assertIn("const currentPoint = draftPoint ? null : characterWizardCurrentPointForStep(stepKey);", ui_body)
        self.assertIn("変更しないなら", ui_body)
        self.assertIn("const existingPoint = characterWizardCurrentPointForStep(stepKey);", complete_body)
        self.assertIn("setCharacterWizardPointForStep(existingPoint, stepKey);", complete_body)
        self.assertIn("const currentStepFallbackPoint = stepKey !== \"finish\" && !characterWizardPointForStep(stepKey)", draw_body)
        self.assertIn("characterWizardDisplayPointForStep(stepKey)", draw_body)

        estimate_lens_body = self.js_function_body(app, "function estimatedEyeLensRadiusForCenters(")
        self.assertIn("const eyeDistance = Math.hypot(", estimate_lens_body)
        self.assertIn("eyeDistance * 0.28", estimate_lens_body)
        self.assertIn("eyeDistance * 0.20", estimate_lens_body)

        wizard_highlight_body = self.js_function_body(app, "function resetCharacterWizardHighlightFromEyes(")
        for fragment in [
            "highlightEyesRaw = cloneEyeCenters(normalized);",
            "state.tearLensRadiusX = radius.x;",
            "state.tearLensRadiusY = radius.y;",
            "state.tearLensRotationLeft = 0;",
            "state.tearLensRotationRight = 0;",
            "state.highlightSize = 14;",
            "highlightPointsRaw = null;",
            "subHighlightPointsRaw = null;",
            "resetHighlightMotionState();",
            "resetGeneratedHighlightCanvases();",
            "return autoPlaceHighlightPoints();",
        ]:
            self.assertIn(fragment, wizard_highlight_body)

        apply_wizard_body = self.js_function_body(app, "function applyCharacterWizardDraft(")
        self.assertIn("const wizardEyeCenters = normalizeEyeCenters([anchors.leftEye, anchors.rightEye])", apply_wizard_body)
        self.assertIn("highlightEyesRaw = wizardEyeCenters;", apply_wizard_body)
        self.assertIn("resetCharacterWizardHighlightFromEyes(wizardEyeCenters);", apply_wizard_body)
        self.assertNotIn("autoPlaceHighlightPoints();", apply_wizard_body)

        self.assertIn(
            "function closeCharacterWizard({ restore = false } = {}) {\n"
            "    const originalHairFocus = characterWizard?.original?.hairFocus;",
            app,
        )
        self.assertIn("hairBundleFocus = normalizeHairBundleFocus(originalHairFocus);", app)

    def test_eye_auto_placement_estimates_from_expression_images(self) -> None:
        app = self.read_text("app.js")
        # 瞳の「自動でおまかせ」は、目を開けた画像と閉じた画像の違いから推定し、できない時だけ仮の位置に置く。
        auto_body = self.js_function_body(app, "function autoDetectEyeCenters(")
        self.assertIn(
            "estimateEyeCentersFromExpressionImages(images.eyesOpenMouthClosed, images.eyesClosedMouthClosed)",
            auto_body,
        )
        self.assertIn("fallbackEyeCentersForAvatar()", auto_body)
        self.assertNotIn("cloneEyeCenters(DEFAULT_EYE_CENTERS)", auto_body)
        # まぶた・まつ毛の分の補正（同梱の 3 キャラで、保存済みの瞳位置との差が目の間隔の 1 割未満になる値）。
        self.assertIn("const EYE_ESTIMATE_DOWN_SHIFT = 0.08;", app)
        self.assertIn("const EYE_ESTIMATE_INWARD_SHIFT = 0.04;", app)
        # 仮の位置は、1024×1536 では以前と同じ・ほかの大きさは比で置く。
        fallback_body = self.js_function_body(app, "function fallbackEyeCentersForAvatar(")
        self.assertIn("CROP.w / DEFAULT_AVATAR_IMAGE_SIZE.w", fallback_body)
        self.assertIn("CROP.h / DEFAULT_AVATAR_IMAGE_SIZE.h", fallback_body)
        # 画像を読む所で失敗しても（キャンバスが使えない等）、推定しないだけにする。
        estimate_body = self.js_function_body(app, "function estimateEyeCentersFromExpressionImages(")
        self.assertIn("catch (error)", estimate_body)
        self.assertIn("return null;", estimate_body)

    def test_gitignore_and_gitattributes_cover_public_cleanup(self) -> None:
        gitignore = self.read_text(".gitignore")
        for item in [
            "__pycache__/",
            "*.py[cod]",
            "node_modules/",
            "*.tgz",
            ".agents/",
            "*.purupuru",
            "assets/*_backup_*/",
            "note_draft_*.md",
            ".DS_Store",
            "Thumbs.db",
            ".vscode/",
            ".idea/",
        ]:
            self.assertIn(item, gitignore)

        gitattributes = self.read_text(".gitattributes")
        for item in [
            ".editorconfig text eol=lf",
            ".gitattributes text eol=lf",
            ".gitignore text eol=lf",
            "LICENSE text eol=lf",
            "*.bat text eol=crlf",
            "*.sh text eol=lf",
            "*.js text eol=lf",
            "*.mjs text eol=lf",
            "*.ts text eol=lf",
            "*.py text eol=lf",
            "*.png binary",
            "*.purupuru binary",
        ]:
            self.assertIn(item, gitattributes)

    def test_development_checks_and_ci_actions_are_pinned(self) -> None:
        readme = self.read_text("README.md")
        usage = self.read_text("docs/usage.md")
        contributing = self.read_text(".github/CONTRIBUTING.md")
        workflow = self.read_text(".github/workflows/ci.yml")
        for command in [
            "node --check app.js",
            "node --check standalone_drawing_avatar_export/standalone-drawing-avatar.js",
            "node tests/js_runtime_checks.mjs",
            "python -m py_compile scripts/run_local_server.py",
            "python -m py_compile scripts/verify_vendor_checksums.py",
            "python -m py_compile scripts/fetch_fonts.py",
            "python scripts/verify_vendor_checksums.py",
            "python -m unittest tests.test_project_static",
        ]:
            self.assertIn(command, readme)
            self.assertIn(command, usage)
            self.assertIn(command, contributing)
            self.assertIn(command, workflow)
        self.assertNotIn("uses: actions/checkout@v4", workflow)
        self.assertNotIn("uses: actions/setup-python@v5", workflow)
        self.assertNotIn("uses: actions/setup-node@v4", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertIn("cancel-in-progress: true", workflow)
        self.assertRegex(workflow, r"uses: actions/checkout@[0-9a-f]{40}")
        self.assertRegex(workflow, r"uses: actions/setup-python@[0-9a-f]{40}")
        self.assertRegex(workflow, r"uses: actions/setup-node@[0-9a-f]{40}")

    def test_github_community_files_and_templates_are_clean(self) -> None:
        owner_placeholder = "OWN" + "ER"
        github_owner_placeholder = "github.com/" + owner_placeholder
        for relative in [
            ".github/CONTRIBUTING.md",
            ".github/CODE_OF_CONDUCT.md",
            ".github/SECURITY.md",
            ".github/SUPPORT.md",
            ".github/ISSUE_TEMPLATE/bug_report.yml",
            ".github/ISSUE_TEMPLATE/feature_request.yml",
            ".github/ISSUE_TEMPLATE/config.yml",
            ".github/pull_request_template.md",
        ]:
            text = self.read_text(relative)
            self.assertNotIn(owner_placeholder, text)
            self.assertNotIn(github_owner_placeholder, text)
        for relative in ["CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "SECURITY.md", "SUPPORT.md"]:
            self.assertFalse((ROOT / relative).exists(), relative)

    def test_public_markdown_relative_links_exist(self) -> None:
        public_markdown_paths = [
            path for path in self.iter_public_paths()
            if path.suffix.lower() == ".md"
        ]
        self.assertTrue(public_markdown_paths)
        root = ROOT.resolve()
        for path in public_markdown_paths:
            text = path.read_text(encoding="utf-8")
            for link in re.findall(r"\[[^\]]+\]\(([^)]+)\)", text):
                target = link.split(" ", 1)[0].strip("<>")
                if not target or target.startswith("#"):
                    continue
                if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):
                    continue
                target = target.split("#", 1)[0]
                if not target:
                    continue
                target_path = (path.parent / target).resolve()
                message = f"{path.relative_to(ROOT)} -> {link}"
                self.assertTrue(str(target_path).startswith(str(root)), message)
                self.assertTrue(target_path.exists(), message)

    def test_no_public_generated_backup_or_raw_material_files(self) -> None:
        forbidden_fragments = [
            "#" + "U",
            "new" + "-character",
            "_backup_",
            "demo-avatar_backup",
            "トマリ" + "素材",
            "新キャラ差し替え",
            "mit" + "suya",
        ]
        self.assertFalse((ROOT / "docs" / "archive").exists())
        for path in self.iter_public_paths():
            relative = path.relative_to(ROOT).as_posix()
            for fragment in forbidden_fragments:
                self.assertNotIn(fragment, relative)
            if path.is_file():
                self.assertNotEqual(path.suffix, ".pyc", relative)
                self.assertNotEqual(path.suffix, ".purupuru", relative)

    def test_public_tree_has_ascii_paths(self) -> None:
        for path in self.iter_public_paths():
            relative = path.relative_to(ROOT).as_posix()
            try:
                relative.encode("ascii")
            except UnicodeEncodeError:
                self.fail(f"Use ASCII file and directory names for public repository paths: {relative}")

    def test_section_nav_is_wired(self) -> None:
        html = self.read_text("index.html")
        app = self.read_text("app.js")

        self.assertIn('"purupuru-section-v1"', app)
        self.assertIn('"purupuru-workspace-v1"', app)
        self.assertIn('"purupuru-adjust-category-v1"', app)
        # 旧2階層タブからの移行読取分岐が残っていること。
        self.assertIn("WORKSPACE_STORAGE_KEY", app)
        self.assertIn("ADJUST_CATEGORY_STORAGE_KEY", app)
        self.assertIn('legacyWorkspace === "adjust"', app)

        target_keys = set(re.findall(r'data-section-target="([^"]+)"', html))
        page_keys = set(re.findall(r'data-section-page="([^"]+)"', html))
        expected_keys = {
            "start",
            "layout",
            "face",
            "mouth",
            "eyes",
            "hair",
            "look",
            "items",
            "output",
            "advanced",
        }
        self.assertEqual(target_keys, expected_keys)
        self.assertEqual(page_keys, expected_keys)
        self.assertEqual(len(target_keys), 10)

        self.assertNotIn("function setWorkspacePage", app)
        self.assertNotIn("function setAdjustCategory", app)
        self.assertNotIn("function bindWorkspaceTabs", app)
        self.assertNotIn("function bindAdjustTabs", app)

    def test_live_bar_is_wired(self) -> None:
        html = self.read_text("index.html")
        css = self.read_text("styles.css")
        app = self.read_text("app.js")

        live_bar_match = re.search(r'<div id="liveBar" class="live-bar"[^>]*>.*?\n  </div>', html, re.DOTALL)
        self.assertIsNotNone(live_bar_match)
        live_bar_html = live_bar_match.group(0)

        for fragment in [
            'id="micButton"',
            'id="faceTrackButton"',
            'id="demoTalkButton"',
            'id="blinkButton"',
            'id="mouseFollowButton"',
            'id="idleMotionButton"',
            'id="centerButton"',
            'id="faceCalibrateButton"',
            'id="statusPill"',
            'id="audioMeter" class="meter"',
            'id="meterFill"',
            'id="meterHalfLine"',
            'id="meterFullLine"',
            'id="mouthReadout"',
            'id="angleReadout"',
            'id="faceTrackStatus"',
            'id="audioError"',
        ]:
            self.assertIn(fragment, live_bar_html)

        # ライブバーは control-card の外(body直下)に独立配置されていること。
        self.assertNotIn('<div class="control-sticky-area">', html)
        self.assertLess(html.index('id="liveBar"'), html.index('class="control-card"'))

        self.assertIn("body.obs-mode .live-bar", css)
        self.assertIn(".chip-solid", css)
        self.assertIn(".chip-quiet", css)
        self.assertIn(".chip-divider", css)
        self.assertIn('.chip[aria-pressed="true"]', css)

        # チップのラベルは .chip-label 経由で書き換える(SVGアイコンを壊さないため)。
        self.assertIn("function setButtonLabel(button, text)", app)
        for button_id in [
            "micButton",
            "faceTrackButton",
            "mouseFollowButton",
            "demoTalkButton",
            "blinkButton",
            "idleMotionButton",
        ]:
            self.assertNotIn(f"ui.{button_id}.textContent =", app)

    def test_all_app_js_id_selectors_exist_in_html(self) -> None:
        """app.js が querySelector(All)("#xxx") で参照する全IDリテラルが、
        index.html に id="xxx" として実在することを悉皆チェックする。

        対象外（意図的に除外）:
        - `#startupError` : 起動時エラー表示のために app.js が
          document.createElement 等で動的生成するIDで、index.html には
          最初から存在しない。
        - bindRangePreviewControl などが使うテンプレートリテラルの
          `` `#${id}` `` 形式の動的セレクタ。下の正規表現は "#xxx" /
          '#xxx' というリテラル文字列だけにマッチするため、これらは
          そもそも抽出対象に含まれない（別途 grep で確認済み）。
        """
        html = self.read_text("index.html")
        app = self.read_text("app.js")

        KNOWN_DYNAMIC_IDS = {"startupError"}

        referenced_ids = set(
            re.findall(r'querySelector(?:All)?\(\s*["\']#([A-Za-z0-9_-]+)["\']\s*\)', app)
        )
        self.assertTrue(
            referenced_ids,
            "querySelector(\"#...\") のIDリテラルが app.js から1件も抽出できませんでした。",
        )

        html_ids = set(re.findall(r'\bid="([^"]+)"', html))

        missing = sorted(
            id_ for id_ in referenced_ids
            if id_ not in html_ids and id_ not in KNOWN_DYNAMIC_IDS
        )
        self.assertEqual(
            missing,
            [],
            f"app.js が参照するIDが index.html に存在しません: {missing}",
        )


if __name__ == "__main__":
    unittest.main()
