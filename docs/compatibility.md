# 互換性と移行

現行の 0.x は開発版です。検証環境は Linux x86_64、[Shiki v0.15.2](https://github.com/ks250206/shiki-lang/releases/tag/v0.15.2)、Edition 2026 です。CI ではこのリリースの CLI を SHA-256 で固定しています。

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
| michi_json の直接登録 | Core VM に制限あり | 対応 | JSON デコード未対応 |
| 契約から生成した登録アダプタ | 対応 | 未検証 | 未検証 |
| 接続元、WebSocket | serve_stream | transport と std.web | ホストに依存、保証外 |
| ファイル | 静的配信・SSG | ホストの権限に依存 | Python による生成をホスト側で実行 |

## 0.x から移行する場合

1. [共通のサンプル](../examples/wasi/src/main.shiki) のように、table のルート値に Handler を実装し、dispatch の分岐を handle に移します。各メソッドとパスは router にそのまま登録できます。接続元などは [Native の例](../examples/native/src/main.shiki) のように外側で補います。サンプルの固定トークンはテスト専用です。
2. ルート固有の層は on_with または on_sync_with に渡します。認証はハンドラの前に登録し、独自のエラー整形は recover_error に集約します。認証拒否も含めて以前と同じ要求で比較します。
3. 個別の with_json から移行する場合は [契約生成の例](features.md) または Native AOT 用の [直接登録](../examples/typed/src/main.shiki) を使えます。Error を網羅的に照合するコードは InvalidInput の分岐を追加してください。独自 Middleware は必要に応じて label、needs_body、deadline を実装します。応答本文を加工する層は needs_response_body で true を返します。finish_body は本文の加工が完了した時点で呼ばれます。ストリームでは本文加工層の after と finish_body を実行しません。独自 StreamHandler は従来の stream を維持できます。共通のヘッダー処理を使う場合は stream_with を実装してください。

非同期の登録メソッドは `dyn Handler + Send + Sync` を受け取ります。従来の `impl michi.Handler` と `.get("/", Hello {})` などの呼び出しはそのまま使えます。v0.13.0 の [#838](https://github.com/ks250206/shiki-lang/issues/838) を避けるための `michi.router.Dispatch` は廃止しました。低レベルの `michi.router.Action.Call` の中身を直接扱うコードは `dispatch(ctx)` を `handle(ctx)` に変更してください。

## v0.14.1 の制限

- `michi_json` の直接登録には Stage 2 が必要です。`shiki run --policy FILE` は Stage 2 でも受理されますが、このルーターでは Core VM が `Task.spawn` を実行できません。`shiki run --target native --policy FILE` を使用してください。
- [型付き JSON の例](../examples/typed/src/main.shiki) を WASI の HTTP ハンドラにすると、`json_body[T]` の `Json.decode` で `SHK-B001` になります。[Shiki ADR 0410](https://github.com/ks250206/shiki-lang/blob/v0.14.1/specification/0410-codec-generic-methods-and-typed-async-handlers.md) にある `Codec` 制約付きメソッドの制限です。通常の `dyn Handler` や `json_key` を使うルートは WASI でも検査しています。

## 回帰テスト

`scripts/test.sh` は優先順位、エラー、層の順序、別パッケージからの利用、WebSocket、誤った型の拒否を検査します。`python3 scripts/api_check.py` は shiki doc の公開型、関数、メソッド、再エクスポートを [基準](public-api.json) と照合します。意図した変更は内容をレビューし、移行手順と合わせて `--update` で更新します。CI は既定のフロントエンドで lint と公開 API の検査を行います。サンプルは独立したパッケージとして検査・実行し、生成物の差分も検査します。

[README](../README.md) のコンパイル環境と Wasmtime、Spin を用意し、`python3 scripts/parity.py` を実行すると、共通のアプリに同じ6件の要求を送り、ステータス、本文、アプリ指定ヘッダー、Allow、WWW-Authenticate、Content-Type を照合します。実行先ごとの Date や転送方式は比較から除きます。
