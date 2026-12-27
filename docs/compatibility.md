# 互換性と移行

現行の 0.x は開発版です。検証環境は Linux x86_64、[Shiki main 51c83cb](https://github.com/ks250206/shiki-lang/tree/51c83cb45101867aadb9c1361a2b77a87b8ce948)、Edition 2026 です。CI ではこのコミットを固定しています。

## v1.0 に向けた互換性の基準

- 安定化対象は `michi.table` の routes、on、group、host、check、select、fetch、with_state、fetch_with_state と、Context のリクエスト、パス・クエリ・ヘッダー取得、標準エラーの HTTP ステータスです。固定パス、制約付き、通常パラメータ、ワイルドカードの優先順位、HEAD と OPTIONS の補完も回帰対象です。
- HTTP ルートの推奨入口は `michi.router()` です。親、グループ、ルートの順に実行し、通過した層の after は逆順です。公開トレイト、SSR、プロキシ、コード生成、コンパイル先での動的ディスパッチは実験的です。非公開フィールドや trie の内部表現は保証しません。
- 0.x の破壊的変更はマイナー更新で移行例を添えます。1.0 以降は安定 API の削除、型・効果の変更、既定挙動の非互換変更をメジャー更新に限定し、少なくとも一つ前のマイナー版で代替 API を告知します。緊急のセキュリティ修正は影響範囲をリリースノートに記録します。

## 対応範囲

| 機能 | Interpreter | Native AOT | WASI 0.2 |
| --- | --- | --- | --- |
| table と名前付き dispatch | 対応 | 対応 | Wasmtime / Spin |
| router、非同期 Handler、Middleware、標準エラー | 対応 | 対応 | Wasmtime / Spin |
| 独自型の LocalKey | json_key または local_key | json_key または local_key | json_key または local_key |
| michi_json の直接登録 | [Shiki #873](https://github.com/ks250206/shiki-lang/issues/873) で停止 | 対応 | 未検証 |
| 契約から生成した登録アダプタ | 対応 | 未検証 | 未検証 |
| 接続元、WebSocket | serve_stream | transport と std.web | ホストに依存、保証外 |
| ファイル | 静的配信・SSG | ホストの権限に依存 | Python による生成をホスト側で実行 |

## 0.x から移行する場合

1. [共通のサンプル](../examples/wasi/src/main.shiki) のように、table のルート値に Handler を実装し、dispatch の分岐を handle に移します。各メソッドとパスは router にそのまま登録できます。接続元などは [Native の例](../examples/native/src/main.shiki) のように外側で補います。サンプルの固定トークンはテスト専用です。
2. ルート固有の層は on_with または on_sync_with に渡します。認証はハンドラの前に登録し、独自のエラー整形は recover_error に集約します。認証拒否も含めて以前と同じ要求で比較します。
3. 個別の with_json から移行する場合は [契約生成の例](features.md) または Native AOT 用の [直接登録](../examples/typed/src/main.shiki) を使えます。Error を網羅的に照合するコードは InvalidInput の分岐を追加してください。独自 Middleware は必要に応じて label、needs_body、deadline を実装します。応答本文を加工する層は needs_response_body で true を返します。finish_body は本文の加工が完了した時点で呼ばれます。ストリームでは本文加工層の after と finish_body を実行しません。独自 StreamHandler は従来の stream を維持できます。共通のヘッダー処理を使う場合は stream_with を実装してください。

[Shiki #838](https://github.com/ks250206/shiki-lang/issues/838) が修正されたため、非同期ルートは `dyn Handler + Send + Sync` を直接保持します。`impl michi.Handler` や `.get("/", Hello {})` の変更は不要です。低レベルの `Action.Call` を直接扱う場合は `dispatch(ctx)` を `handle(ctx)` に戻してください。

## v0.13.0 タグを使っている場合

- `shiki test` で `std.serde` と `Json.encode` を併用すると [#837](https://github.com/ks250206/shiki-lang/issues/837) が発生します。`SHIKI_STAGE2_BIN` を設定している場合は、michi 本体に加え、`import michi` を使うアプリのテストでも v0.13.0 のホストインタプリタを `SHIKI_FRONTEND=stage0 shiki test` で選択します。
- `michi_json` は [#835](https://github.com/ks250206/shiki-lang/issues/835) と [#836](https://github.com/ks250206/shiki-lang/issues/836) の修正を含む上記コミットを使ってください。

## 回帰テスト

CI では `python3 scripts/parity.py` で4環境の応答も比較します。`scripts/test.sh` は優先順位、エラー、層の順序、別パッケージからの利用、WebSocket、誤った型の拒否を検査します。`SHIKI_FRONTEND=stage0 python3 scripts/api_check.py` は shiki doc の公開型、関数、メソッド、再エクスポートを [基準](public-api.json) と照合します。意図した変更は内容をレビューし、移行手順と合わせて `--update` で更新します。CI はサンプルを独立したパッケージとして検査・実行し、生成物の差分も検査します。

[README](../README.md) のコンパイル環境と Wasmtime、Spin を用意し、`python3 scripts/parity.py` を実行すると、共通のアプリに同じ6件の要求を送り、ステータス、本文、アプリ指定ヘッダー、Allow、WWW-Authenticate、Content-Type を照合します。実行先ごとの Date や転送方式は比較から除きます。
