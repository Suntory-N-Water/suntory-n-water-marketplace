# 内容の種類ごとの組み立て方

内容を「読ませるもの」ではなく「見て理解できるもの」に分解するための、ブロックの組み合わせ例。HTMLタグは `scripts/build_html.py` が出力するため、ここでは spec のブロックだけを示す。

## 種類ごとの構成

| 入力 | 冒頭 | 中盤 | 末尾 |
| --- | --- | --- | --- |
| 仕様書 | `summary` | `diagram`(構成)、`table`(要件、API)、`code`(リクエストとレスポンス) | `banner`(リスク、未決事項)、`raw_markdown` |
| 選択肢の比較 | `summary` | `cards`(各案の要点、推奨だけ `emphasis`)、`table`(判断軸ごと) | `banner`(注意点) |
| 仕組みが違う案の比較 | `summary` | `columns`(案ごとに `diagram` と `list`) | `table`(判断軸ごと) |
| 調査メモ、記事 | `summary`、`cards`(主要な数値) | `bars`、`table`、`diagram` | `flow`(次のアクション)、`resources` |
| 障害報告 | `summary`、`cards`(影響範囲) | `flow`(時系列)、`diagram`(原因の箇所を `error` にする) | `table`(再発防止策、担当、期限) |
| 業務フロー | `summary` | `diagram`(`lane` で担当者を分ける) | `table`(手順ごとの入力と出力) |
| テーブル設計 | `summary` | `diagram`(`fields` で列を書く) | `table`(変更点)、`code`(SQLの修正前と修正後) |

## `flow` と `diagram` の使い分け

- 一直線に進み、分岐や合流がないものは `flow`。番号と進捗を表示できる。
- 分岐、合流、往復、並列があるもの、または要素どうしの関係を示すものは `diagram`。

## `columns` で案を並べる

文章では違いが伝わりにくい案を、同じ構成の図と箇条書きで左右に並べる。違う点だけが目に入るよう、左右でブロックの種類と順番を揃える。`diagram` の向きは図ごとに自動で決まるため、左右の図にはどちらも `"direction": "down"` を書いて揃える。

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

## `code` で修正前と修正後を並べる

```json
{
  "type": "code",
  "items": [
    { "title": "修正前", "tag": { "text": "Bad", "kind": "error" }, "text": "HTTP/1.1 200 OK\n\n{ \"success\": false }" },
    { "title": "修正後", "tag": { "text": "Good", "kind": "success" }, "text": "HTTP/1.1 403 Forbidden\n\n{ \"status\": 403 }" }
  ]
}
```

## `bars` で内訳を見せる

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

`max` を省略すると、最も長い棒が全幅になる。`display` か `unit` に `%` があるときは100を全幅にする。

## `banner` と `notice` の使い分け

`banner` は必ず読んでほしい内容だけに使う。1ページに何個も並ぶと、どれが重要か分からなくなる。読み飛ばしても本文が通じる補足、前提、例は `notice` にする。
