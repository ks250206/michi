# 変更履歴

0.x の間は、公開 API を互換性なく変更することがあります。

## 未リリース

最初のリリース 0.1.0 に含める変更です。

### 追加

- HTTP ルーターとミドルウェア、OpenAPI・RPC・TypeScript SDK の生成、リバースプロキシ、SSR・SSG ([#32](https://github.com/ks250206/michi/pull/32))
- Interpreter・Native AOT・WASI で共用する Router と、Native AOT 向けの型付き JSON 登録 `michi_json` ([#33](https://github.com/ks250206/michi/pull/33))
- 型付きの `michi.dispatch`、本文の上限、認可条件の合成（`michi.guard`） ([#60](https://github.com/ks250206/michi/pull/60))
- 接続元の IP 制限、署名付き Cookie、リクエストごとの CORS 判定 ([#61](https://github.com/ks250206/michi/pull/61))
- 一致したルートの登録パターンを取得できる `Context.route`

### 変更

- Shiki v0.14.1 に対応 ([#34](https://github.com/ks250206/michi/pull/34))
- 連携 CI で検査する kensa・keiyaku・shazo・sekisho・shiki-examples のリビジョンを更新
