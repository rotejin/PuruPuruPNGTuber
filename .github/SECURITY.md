# セキュリティポリシー / Security Policy

> English follows the Japanese.

## 対象のバージョン

最新のリリースと `main` ブランチを対象に修正します。

## 脆弱性の報告

**脆弱性の詳しい内容を、公開の Issue に書かないでください。**

このリポジトリの **Security** タブ → **Report a vulnerability** から、非公開で報告してください（GitHub の Private vulnerability reporting）。

この方法が使えない場合は、作者の X（[@rotejin](https://x.com/rotejin)）に DM で連絡してください。

書いてほしいこと:

- 影響のあるファイルや機能
- 再現の手順
- 期待した動作と、実際の動作
- OS と、ブラウザのバージョン
- 安全に共有できるなら、再現に使うファイル

利用者に影響しうる問題の、攻撃の手順を、公開の場に書かないでください。

## この仕組みの作り（安全面）

- このアプリは、手元の PC の中で動かす作りです。
- 表示用のサーバー（`scripts/run_local_server.py`）は、**この PC の中（127.0.0.1）からだけ**つながります。ほかの PC からは開けません。
- OBS 用の API（`/api/obs/*`）は、`127.0.0.1`・`localhost` からの利用だけを想定しています。Host・Origin・Referer が、この PC の物であるリクエストだけを受け付けます。
- 表示用のサーバーは、OBS 用の API に、CORS を許可するヘッダーを付けません。
- OBS へ渡すスナップショットには、アバターの画像、アイテムの画像、設定が入ることがあります。利用者のデータとして扱ってください。
- DNS リバインディングへの備え（OBS 用の API）は、回帰テストで確かめています。
- 表示用のサーバーは、CSP と Permissions-Policy のヘッダーを付けます。
- カメラとマイクのデータは、ブラウザの中で処理します。
- 顔の追跡に使う MediaPipe は、`vendor/mediapipe/` に同梱した物を、手元から読み込みます。外の CDN は使いません。

## English

### Supported versions

Security fixes target the latest release and the `main` branch.

### Reporting a vulnerability

Do not open a public issue for vulnerability details.

Use the repository **Security** tab and choose **Report a vulnerability** (GitHub private vulnerability reporting).

If that is not possible, send a direct message to the author on X: [@rotejin](https://x.com/rotejin).

Please include:

- Affected file or feature
- Steps to reproduce
- Expected and actual behavior
- Browser/OS information
- Any proof-of-concept, if safe to share

Do not publicly post exploit details for issues that could affect users.

### Security notes

- The app is designed to run locally.
- The local server (`scripts/run_local_server.py`) listens on `127.0.0.1` only.
- OBS helper APIs are intended for `127.0.0.1` / `localhost` use.
- OBS helper API requests are restricted to trusted local Host / Origin / Referer values.
- The local server does not add CORS allow headers for OBS helper APIs.
- OBS snapshots may contain user avatar images, item images, and settings. Treat them as user data.
- DNS rebinding protections for local OBS helper APIs are covered by regression tests.
- The local server sends CSP and Permissions-Policy headers.
- Camera and microphone data are processed in the browser.
- MediaPipe face tracking assets are vendored under `vendor/mediapipe/` and loaded locally at runtime; no external CDN is used.
