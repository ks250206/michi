# 変更履歴

0.x の間は、公開 API を互換性なく変更することがあります。

## 未リリース

- `App[T]` に HTTP メソッド別のルート登録を追加しました。追加パッケージ `michi_effects` では DB や乱数を使うハンドラを直接登録できます（Shiki v0.14.3、Native AOT）。
- Router で設定やサービスを型付きで渡す `with_state` と、ハンドラの入力と応答を変換する `Extractor`、`IntoResponse`、`invoke` を追加しました。

## 0.2.0

### 追加

- 一致したルートの登録パターンを取得できる `Context.route` ([#64](https://github.com/ks250206/michi/pull/64))
- 別の HTTP アプリを組み込む `mount` と、範囲ごとに 404 とエラー処理を設定する `scope` ([#62](https://github.com/ks250206/michi/pull/62))
- 末尾スラッシュの統一、メソッドの上書き、表現と言語の選択、`Server-Timing`、開発用の JSON 整形 ([#62](https://github.com/ks250206/michi/pull/62))

### 変更

- 応答キャッシュは `Server-Timing` を含む応答を保存しません ([#62](https://github.com/ks250206/michi/pull/62))
- 連携 CI で検査するリビジョンを更新し、計測用の `observe_michi` を検査対象に追加

## 0.1.0

最初のリリースです。

### 追加

- HTTP ルーターとミドルウェア、OpenAPI・RPC・TypeScript SDK の生成、リバースプロキシ、SSR・SSG ([#32](https://github.com/ks250206/michi/pull/32))
- Interpreter・Native AOT・WASI で共用する Router と、Native AOT 向けの型付き JSON 登録 `michi_json` ([#33](https://github.com/ks250206/michi/pull/33))
- 型付きの `michi.dispatch`、本文の上限、認可条件の合成（`michi.guard`） ([#60](https://github.com/ks250206/michi/pull/60))
- 接続元の IP 制限、署名付き Cookie、リクエストごとの CORS 判定 ([#61](https://github.com/ks250206/michi/pull/61))

### 変更

- Shiki v0.14.1 に対応 ([#34](https://github.com/ks250206/michi/pull/34))
- 連携 CI で検査する kensa・keiyaku・shazo・sekisho・shiki-examples のリビジョンを更新
