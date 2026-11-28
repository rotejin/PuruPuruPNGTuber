# 開発への参加 / Contributing

> English follows the Japanese.

ぷるぷる PNGTuber に関心を持っていただき、ありがとうございます。個人で作っているプロジェクトのため、返事や取り込みは できる範囲で行います。

送ってもらったコードと文書は、送る前に別の条件を明示した場合を除き、Apache License 2.0 で提供されることに同意したものとします。

## 送る前に

- [README.md](../README.md)、[SECURITY.md](./SECURITY.md)、[SUPPORT.md](./SUPPORT.md) を読んでください。
- 大きな変更は、先に Issue で相談してください。小さな修正（誤字、文書の改善、明らかな不具合の修正）はそのまま送ってかまいません。
- 脆弱性は公開の Issue に書かず、[SECURITY.md](./SECURITY.md) の方法で報告してください。
- 素材（画像など）は、自分が権利を持っているか、提供する許可がある物だけを送ってください。
- 公開したくないキャラクター、元の素材のフォルダ、書き出した `.purupuru` ファイル、バックアップ、個人情報が写ったスクリーンショットを含めないでください。

## 確かめること

送る前に、次を実行してください。

```bash
node --check app.js
node --check standalone_drawing_avatar_export/standalone-drawing-avatar.js
node tests/js_runtime_checks.mjs
python -m py_compile scripts/run_local_server.py
python -m py_compile scripts/verify_vendor_checksums.py
python -m py_compile scripts/fetch_fonts.py
python scripts/verify_vendor_checksums.py
python -m unittest tests.test_project_static
```

## Pull Request で気をつけること

- 変更は、1 つの目的にしぼる。
- 動きを変えたら、文書も直す。
- 画面を変えたときは、役に立つなら、変える前とあとのスクリーンショットを添える。
- 大きな作り直しと、機能の追加を、1 つにまぜない。
- 表示用のサーバーの待ち受け先（`127.0.0.1`）や、OBS 用の API の確認（Host・Origin・Referer）、CSP をゆるめる変更は、受け付けていません。
- `vendor/` の中は変えない（同梱した外部の物。チェックサムと合わなくなります）。更新の手順は [docs/vendor-update.md](../docs/vendor-update.md) にあります。
- 新しいファイルは、ライセンスと素材への影響を確かめる。コードと文書は Apache-2.0、同梱のデモ用の画像などは別の条件です（[ASSET_LICENSE.md](../ASSET_LICENSE.md)）。

---

## English

Thanks for your interest in PuruPuru PNGTuber. This is a personal project, so replies and merges are best-effort.

By contributing software code or documentation text, you agree that your contribution is provided under the Apache License 2.0 unless explicitly stated otherwise before submission.

### Before contributing

- Read [README.md](../README.md), [SECURITY.md](./SECURITY.md), and [SUPPORT.md](./SUPPORT.md).
- Please open an issue first for larger changes. Small fixes (typos, documentation, obvious bugs) can be sent directly.
- Report vulnerabilities privately as described in [SECURITY.md](./SECURITY.md), not in public issues.
- Do not submit assets unless you own them or have permission to contribute them.
- Do not include private characters, raw material folders, generated `.purupuru` files, backups, or screenshots containing private information.

### Development checks

Run the commands listed above before submitting changes.

### Pull request expectations

- Keep changes focused.
- Update documentation when behavior changes.
- Include before/after screenshots for UI changes when useful.
- Avoid large refactors mixed with feature changes.
- Changes that loosen the local server's bind address (`127.0.0.1`), the Host / Origin / Referer checks on the OBS helper APIs, or the CSP are not accepted.
- Do not change anything under `vendor/` (bundled third-party files with checksums). See [docs/vendor-update.md](../docs/vendor-update.md) for the update procedure.
- Review license and asset impact for any new files. Code and documentation are Apache-2.0; bundled/demo visual assets are separate ([ASSET_LICENSE.md](../ASSET_LICENSE.md)).
