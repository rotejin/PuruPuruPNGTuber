# 変更履歴 / Changelog

このプロジェクトの主な変更を記録します。
All notable changes to PuruPuru PNGTuber will be documented here.

## Unreleased

### 修正 / Fixed

- お絵描きキャラの「書き直し」を開いたまま別のキャラに切り替えてから反映すると、書き直したキャラの動きの設定が、その時に表示していたキャラの設定で置き換わっていた。表示していたキャラのまだ保存されていない変更も消えていた。今は、反映するときに書き直しのキャラへ切り替えてから更新する（切り替えの前に、表示していたキャラの変更を保存する）。切り替えられない時は反映しない。
- 同梱の「キャラ2」を自動で登録するとき、条件によっては、利用者が作ったキャラ（コピーや読み込んだキャラなど）をキャラ2で上書きしていた。今は「キャラ3」と同じく、新しいキャラとして足すだけで、既存のキャラは置き換えない。
- 単体お絵描き版で、エラーなく保存できたプロジェクトJSONが、後から読み込めないことがあった（1レイヤーに17枚以上のPNG・合計16MB超・3MB近いPNG）。保存の前に読み込みと同じ決まりで確かめ、読めない物は保存せずに知らせる（未保存のまま残る）。読み込みの上限を広げ（1レイヤー64枚・64MBまで、3MB近いPNGも可）、以前に保存したファイルも開けるようにした。PNGの取り込みは今まで通り1レイヤー16枚までで、超える時は取り込まずに知らせる。
- PNGアイテムを取り込むとき、透明な余白を切って描き直したPNGが3MBを越えることがあった（減色PNGは数倍になる）。それをそのまま保存していたため、書き出した `.purupuru` を読み込むと「3MB以下のPNGにしてください」で失敗した。今は、描き直しが3MBを越える時は元のPNGを使う。以前に書き出したパッケージも読めるよう、パッケージの中のアイテムは12MBまで受け付ける。
- 「現在のキャラをOBSへ反映」で、大きめのアバター画像（PNGで約3.75MB以上）があると、編集画面では反映したと出るのに、OBSの画面では読み込めずに元のキャラのままだった。OBSの画面の上限を、アバター画像の上限（1枚12MB）とPNGアイテムの上限（パッケージから読める12MBのPNG）に合わせた。編集画面は、送る前にOBSの画面と同じ決まりで確かめ、越える時は送らずに理由を出す。
- 「自動でおまかせ」（瞳・ハイライト・顔の奥行き・首）・髪束の「標準テンプレ」・ワープの「キー初期化」「全初期化」「ワープ読込」・「保存した状態に戻す」・新キャラ作成の表示の大きさと位置のボタンで、キャラに保存される値が変わっても「未保存」にならず、自動保存が走らなかった（切り替え・タブを閉じる時には書き出していたが、閉じる時の書き出しが終わらないと失われた）。今はこれらのボタンでも未保存にして自動保存する。マウス追従・待機ゆれは、キャラごとではない共通の切り替えなので、今まで通り未保存にしない。
- 書き出した `.purupuru` のサムネイルが画面の大きさのままで、読み込むと捨てられ、キャラ一覧が仮の表示（☆）になっていた。今はキャラ一覧と同じ縮小サムネイル（長辺512px）を入れる。
- 瞳の「自動でおまかせ」が、画像を見ずに1024×1536用の固定の位置へ印を置いていたため、ほかの大きさのキャラ（同梱のキャラ2・3など）では、印が顎や胸のあたりに飛んでいた。今は、目を開けた画像と閉じた画像の違いから瞳の位置を推定する（同梱の3キャラで、保存済みの位置との差は目の間隔の1割未満）。推定できない時は、キャラの大きさに合わせた仮の位置に置く。
- お絵描き（本体・単体版）のブラシの太さが、ショートカットの `]` で400まで太くなり、スライダーは端に張り付いたまま、数字だけが400pxになっていた（`[` では1px）。今はスライダーと同じ2〜160にそろえた。
- ローカルサーバーを起動するバッチで、`py` があってもPython 3.10以上が動かない時に、`python` の方を試さずに止まっていた。今は、動くPythonを順に探す。
- OBS連携で、OBSへの反映（キャラ）やプリセットの切り替えが、ときどきOBSの画面に届かなかった（毎秒20〜30回の顔の向きの送信が、送る前の反映を上書きしていた）。今は種類ごとに最新を持ち、取りこぼさない。ローカルサーバーを起動し直した後に、OBSの画面のアバターが約1.2秒正面で固まることがあったのも直した（中身の無い入力を送らない・古い入力は送り直さない）。OBSの画面がつながり直した時は、取りこぼした物をサーバーが送り直し、同じキャラは読み直さない。OBSの画面を開いた時に、反映したキャラに入っていた古いプリセットが、その後に切り替えたプリセットを上書きしていたのも直した（届いた順に当てる）。

Re-editing a drawn character, switching to another character, and then applying the edit replaced the drawn character's motion settings with those of the character on screen, and lost that character's unsaved changes. Applying now switches back to the drawn character first (saving the current character's changes before the switch), and does nothing if the switch fails. Seeding the bundled "キャラ2" could overwrite one of the user's own characters (a copy, an imported character, and so on); it is now always added as a new character, like "キャラ3". In the standalone drawing tool, a project JSON that saved without errors could fail to load later (17 or more PNGs in one layer, more than 16 MB in total, or a PNG close to 3 MB). Saving now checks the project with the same rules as loading and, if it would not load, refuses and keeps the unsaved state; loading accepts up to 64 PNGs per layer and 64 MB, so files saved by earlier versions open again. Importing is still limited to 16 PNGs per layer. Importing a PNG item trims its transparent margins and re-encodes it, which could make it larger than 3 MB (palette PNGs grow several times); the item was saved anyway, and the exported `.purupuru` then failed to load. The original PNG is now kept when the re-encoded one would exceed 3 MB, and packages accept items up to 12 MB so that files exported by earlier versions load again. "OBSへ反映" with a large avatar image (about 3.75 MB or more as PNG) reported success, but the OBS page could not load the snapshot and kept the old character; the OBS page now accepts avatar images up to the avatar image limit (12 MB as a data URL) and items up to the package item limit, and the editor checks the snapshot with the same rules before sending it. Several buttons that change saved character settings (the "自動でおまかせ" buttons for eyes, highlights, face depth and neck, the hair bundle template, the warp key/all reset and warp load, restoring the saved state, and the view size/position buttons of the new character wizard) did not mark the character as unsaved, so autosave did not run; they now do. Mouse follow and idle motion are shared runtime toggles, not per-character settings, and still do not. The thumbnail in an exported `.purupuru` was the full screen size and was dropped on import, leaving a placeholder (☆) in the character list; exports now include the same downscaled thumbnail (512 px on the long side) as the character list. The eye "自動でおまかせ" button ignored the images and placed the markers at fixed positions meant for 1024×1536, so on characters of other sizes (such as the bundled キャラ2 and キャラ3) they landed on the chin or chest. It now estimates the eye centers from the difference between the eyes-open and eyes-closed images (within 10% of the eye distance from the saved positions on the three bundled characters), and falls back to positions scaled to the character size. The drawing brush size (in the app and the standalone tool) could be raised to 400 with the `]` shortcut while the slider stopped at its end; it now stays within the slider range of 2 to 160. The local server launcher stopped when `py` existed but could not run Python 3.10+, instead of trying `python`; it now tries each launcher in turn. With OBS integration, a character pushed to OBS or a preset change sometimes never reached the OBS page, because the 20-30 pose updates per second overwrote it before it was sent; the local server now keeps the latest event of each type. After the local server restarted, the avatar on the OBS page could freeze facing forward for about 1.2 seconds; empty and stale input is no longer sent. When the OBS page reconnects, the server resends what it missed, and the same character is not reloaded. Opening the OBS page could also apply the older preset stored in the pushed character over a preset chosen afterwards; snapshots and presets are now applied in the order they arrive.

### その他 / Other

- セキュリティポリシー、サポート、開発への参加の案内、Issue と Pull Request のテンプレートを、日本語と英語の併記にし、公開前のままだった記述を直した。作者の連絡先（X）を足した。
- GitHub Actions を更新した（checkout v7.0.1、setup-python v7.1.0、setup-node v7.1.0）。
- 白紙の Issue を作れないようにし、テンプレートから選ぶ形にした。
- CI が、Pull Request のたびに 2 回走っていたのを、1 回にした（push での実行を `main` だけにした）。
- ローカルサーバーの静的な配信でも Host を確かめる（DNS リバインディングで、ほかのサイトから手元のファイルを読まれないように）。OBS 連携の SSE で `Cache-Control` を 2 回送っていたのを 1 回にした。
- 静的検査が、手元の `.venv`・`node_modules` などに入った物まで見て落ちることがあったのを、公開される物（git が追跡している物と、まだ追加していないが無視されていない物）だけを見るようにした。vendor のチェックサムの検査が、空の一覧・形の違う値・一覧に無いファイルを見逃していたのを直した。
- 使い方の古いタブ名（「調整」タブ）と、基準値の案内の古い区画名（「配信・保存」）を「はじめる」に直した。同梱キャラの説明書のファイル一覧の漏れ（`items/hairpin.png`・`default-settings.json`）を足した。

Made the security, support and contributing guides and the issue and pull request templates bilingual (Japanese and English), removed wording left over from before the public release, and added the author's contact (X). Updated GitHub Actions (checkout v7.0.1, setup-python v7.1.0, setup-node v7.1.0). Blank issues are disabled; choose a template instead. The local server now checks the Host header for static files too (against DNS rebinding), and sends `Cache-Control` once on the OBS event stream. The static tests now look only at files that would be published (tracked or not ignored), so local `.venv` or `node_modules` content no longer breaks them, and the vendor checksum check now fails on an empty list, a malformed hash, or an unlisted file. Outdated section names in the usage guide and in a status message now say "はじめる", and missing files were added to the bundled avatars' file lists.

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
