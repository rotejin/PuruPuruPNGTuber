# 変更履歴 / Changelog

このプロジェクトの主な変更を記録します。
All notable changes to PuruPuru PNGTuber will be documented here.

## Unreleased

アプリの動きは、v0.1.0 と同じです。 / The app behaves the same as v0.1.0.

- セキュリティポリシー、サポート、開発への参加の案内、Issue と Pull Request のテンプレートを、日本語と英語の併記にし、公開前のままだった記述を直した。作者の連絡先（X）を足した。
- GitHub Actions を更新した（checkout v7.0.1、setup-python v7.1.0、setup-node v7.1.0）。
- 白紙の Issue を作れないようにし、テンプレートから選ぶ形にした。
- CI が、Pull Request のたびに 2 回走っていたのを、1 回にした（push での実行を `main` だけにした）。

Made the security, support and contributing guides and the issue and pull request templates bilingual (Japanese and English), removed wording left over from before the public release, and added the author's contact (X). Updated GitHub Actions (checkout v7.0.1, setup-python v7.1.0, setup-node v7.1.0). Blank issues are disabled; choose a template instead.

## [0.1.0] - 2026-07-04

最初の公開版です。 / First public release.

- Enriched hair spring physics for a snappier, more elastic look (reference-video based): stiffer tip springs with lower damping ratio (★5), vertical squash-and-stretch that fans hair outward on downward head motion (★9), and an S-curve bend term that propagates head motion from root to tip as a whip-like wave (★10).
- Added the "draw a new character" feature: paint face, eye, mouth, and hair layers in the browser and auto-compose the six expression PNGs into a new character, with brush stabilization, pen pressure, zoom/pan, expression previews, and keyboard shortcuts.
- Added re-editing of drawn characters from the character menu.
- Added character deletion from the character switcher, including suppression of automatic demo character re-seeding after deletion.
- Added a one-time managed refresh so bundled character 2/3 profiles stored in the browser are re-synced to the repository default settings.
- Added the standalone drawing tool export under `standalone_drawing_avatar_export/`.
- Vendored MediaPipe Tasks Vision assets locally for camera-based face tracking.
- Changed face tracking to CPU delegate by default, limited detection to 15fps, and kept GPU as explicit opt-in via `?faceDelegate=gpu`.
- Hardened autosave, IndexedDB profile writes, OBS helper communication, SSE reconnect handling, and local-server request body handling.
- Added CI, Dependabot, security headers/guards, and regression coverage for package/import/server safety checks.
- Prepared repository structure for a future public release.
- Renamed the bundled sample character directory to `assets/demo-avatar/`.
- Added public-facing documentation, support, security, contribution, and GitHub template files.
- Switched software code and documentation text to Apache License 2.0.
- Kept bundled visual assets under a separate asset license.

[0.1.0]: https://github.com/rotejin/PuruPuruPNGTuber/releases/tag/v0.1.0
