# 用途別の構成例

資料の用途ごとに、ブロックの組み合わせとspecの例を示す。

## 構成の一覧

| 入力 | 冒頭 | 中盤 | 末尾 |
| --- | --- | --- | --- |
| 仕様書 | `summary` | `diagram`(構成)、`table`(要件、API)、`code`(リクエストとレスポンス) | `banner`(リスク、未決事項)、`raw_markdown` |
| 選択肢の比較 | `summary` | `cards`(各案の要点、推奨だけ `emphasis`)、`table`(判断軸ごと) | `banner`(注意点) |
| アーキテクチャの比較 | `summary` | `columns`(案ごとに `diagram` と `list`) | `table`(判断軸ごと) |
| 調査メモ、記事 | `summary`、`cards`(主要な数値) | `bars`、`table`、`diagram` | `flow`(次のアクション)、`resources` |
| 障害報告 | `summary`、`cards`(影響範囲) | `flow`(時系列)、`diagram`(原因の箇所を `error` にする) | `table`(再発防止策、担当、期限) |
| 業務フロー | `summary` | `diagram`(`lane` で担当者を分ける) | `table`(手順ごとの入力と出力) |
| テーブル設計 | `summary` | `diagram`(`fields` で列を書く) | `table`(変更点)、`code`(SQLの修正前と修正後) |

## `flow` と `diagram` の使い分け

- `flow`: 分岐のない手順。番号と進捗を表示できる。
- `diagram`: 分岐、合流、並列処理、双方向の通信があるフローや、要素間の関係。

## `columns` で2案を比較する

比較しやすいよう、各列のブロックの種類と順番を揃える。`diagram` を並べるときは、図の向きも `direction` で揃える。

```json
{
  "type": "columns",
  "items": [
    {
      "title": "WebSocket",
      "blocks": [
        { "type": "diagram", "direction": "down", "edges": [["ブラウザA", "サーバー"], ["サーバー", "ブラウザB"]] },
        { "type": "list", "items": ["すべてのデータがサーバーを通る"] }
      ]
    },
    {
      "title": "WebRTC",
      "tag": { "text": "採用", "kind": "success" },
      "blocks": [
        { "type": "diagram", "direction": "down", "edges": [{ "from": "ブラウザA", "to": "ブラウザB", "label": "直接", "both": true }] },
        { "type": "list", "items": ["接続後はサーバーを通らない"] }
      ]
    }
  ]
}
```

## `code` で修正前後を比較する

```json
{
  "type": "code",
  "items": [
    { "title": "修正前", "tag": { "text": "Bad", "kind": "error" }, "text": "HTTP/1.1 200 OK\n\n{ \"success\": false }" },
    { "title": "修正後", "tag": { "text": "Good", "kind": "success" }, "text": "HTTP/1.1 403 Forbidden\n\n{ \"status\": 403 }" }
  ]
}
```

## `bars` で内訳を表示する

```json
{
  "type": "bars",
  "title": "応答時間の内訳",
  "series": ["DB", "外部API", "描画"],
  "unit": "ms",
  "items": [
    { "label": "改善前", "values": [420, 310, 90] },
    { "label": "改善後", "values": [80, 310, 90] }
  ]
}
```

グラフの最大値は `max` で指定する。省略した場合はデータの最大値になり、`display` か `unit` に `%` が含まれる場合は100になる。

## `banner` と `notice` の使い分け

- `banner`: 必ず読んでほしい重要な情報。多用すると重要度が伝わらなくなる。
- `notice`: 読まなくても本文を理解できる補足情報。
