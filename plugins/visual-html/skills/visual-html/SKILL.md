---
name: visual-html
description: 会話、Markdown、仕様書、調査メモ、比較表、記事、レポートを、デジタル庁デザインシステムに沿った構成図・フロー図・カード・表つきの読みやすい単一HTMLにして、ブラウザで開くスキル。ユーザーが「HTML化」「図解して」「構成図にして」「視覚的に整理して」「ブラウザで見たい」「仕様書を読みやすくして」と依頼したら、このスキルを使う。ローカルで見る前提で、共有URLの発行や公開はしない。
---

# Visual HTML

会話やファイルの内容を、デジタル庁デザインシステム(DADS)に沿った図解つきの単一HTMLにして、完成したらその場で開く。

AIが毎回違う図解を書くと表示が崩れ、出力トークンも増える。そのため、AIが書くのは内容を表すJSON(spec)だけにする。CSSとHTMLタグは `scripts/build_html.py` が組み立てるので、毎回同じデザインになり、HTMLエスケープもスクリプトが行う。

## 作業手順

### 1. 入力を決める

ファイルがあれば読む。なければ会話の直近内容を使う。URLなら、取得した内容がMarkdownとして保存された場所を確認する。

### 2. 内容を整理する

- 仕様書は、要約、要件、API、リスク、未決事項に分ける。
- 比較は、結論、選択肢、判断理由、注意点に分ける。
- 調査メモや記事は、結論、根拠、次のアクションに分ける。

### 3. 図解方針を決める

カード、表、流れ、構成図、グラフのどれかで、最低1つは視覚化する。どれを使うかは下の「ブロックの選び方」で決める。複数の要素が互いにつながる内容(システム構成、データの流れ、状態遷移、テーブルの参照関係、担当者をまたぐ業務)は、文章や表より `diagram` のほうが早く伝わる。

### 4. specを書く

specを `~/.cache/visual-html/{slug}.json` に書く(ディレクトリがなければ作る)。書式の見本は `assets/example-spec.json`。プラグインの更新でスキルのディレクトリが置き換わると生成物が消えるため、スキルのディレクトリには保存しない。呼び出し元リポジトリ直下にも置かない。

### 5. HTMLを生成して開く

新規作成時は初回のみ `--open` を付ける。

```bash
python3 <skill-dir>/scripts/build_html.py ~/.cache/visual-html/{slug}.json ~/.cache/visual-html/{slug}.html --open
```

既存HTMLを編集・再生成するときは、`--open` を付けない。

```bash
python3 <skill-dir>/scripts/build_html.py ~/.cache/visual-html/{slug}.json ~/.cache/visual-html/{slug}.html
```

`build_html.py` は、`~/.cache/visual-html/` 配下に出力するときにローカルHTTPサーバー(Python標準ライブラリ)をバックグラウンドで起動し、初回作成時のみHTMLをブラウザで開く。すでに同じHTMLファイルが存在するときは `--open` を付けても二重に開かず、ブラウザで開いているタブが自動で再読み込みされる。タブを開き直したいとユーザーが明示的に求めたときだけ `--force-open` を使う。

`--open` は、macOSでは `open`、WSLでは `explorer.exe`、その他のLinuxでは `xdg-open` を呼ぶ。

入力がMarkdownファイルのときは `--source <原文.md>` を付ける。付けると次の2つをスクリプトが行う。
- AIが写し間違えないように、specに `title` と `source_url` がなければ、原文のfrontmatter(`title`、`source`、`url` など)から補う。
- AIが写し間違いに気づけるように、specに書いた数値と `` `識別子` `` のうち、原文にないものを `warning:` に出す。集計して作った値も出るので、原文と見比べて判断する。

原文は `raw_markdown` ブロックで添付する。AIが書き写すと誤記が入るため、`path` にファイルを指定してスクリプトに読ませる。frontmatterは原文表示から除かれる。`raw_markdown` はそれ自体が折りたたみで表示されるので、`details` で包まない(`details` は `text` だけを取り、`blocks` を入れられない)。

specの形式が多少ずれていても、スクリプトは停止せず補正してHTMLを出力する(表の列数の不一致、数値の誤り、未対応の種別など)。補正した内容は標準エラー出力の `warning:` に出る。形式が合っているかをユーザーに確認しない。スクリプトが停止してエラーになるのはJSONとして読めない場合だけで、その場合はJSONの構文を直して再実行する。

### 6. warningを確認する

`warning:` が出たときだけ、内容がずれていないかを見て、必要ならspecを直して再実行する(`--open` は付けない)。`warning:` がなければ、次の手順へ進む。

### 7. 結果を伝える

作成した旨(更新時は更新した旨)を1文で短く返す。HTMLのファイルパスやURLは書かない。

## ブラウザ上のコメントへの対応

ローカルサーバー経由で開いたHTMLでは、ユーザーが本文のテキストを選択してコメント(質問や修正依頼)を付けられる。未対応のコメントはプラグイン同梱の `UserPromptSubmit` フックによって次のプロンプトに自動注入される。

### 1. コメント内容を確認する

各コメントの引用箇所と質問・要望を確認する。

### 2. 回答・図解を更新する

回答が必要な内容は返答で説明し、図解の追記・修正が必要な場合は対象のspecを編集して `build_html.py` を `--open` なしで再実行する(開いているタブが自動で更新される)。

### 3. コメントを解決済みにする

対応が完了したコメントは、注入された案内に従って次のコマンドを実行し、解決済みにする。

```bash
python3 <skill-dir>/scripts/resolve_comment.py <id> [<id> ...]
```

ブラウザ側の保存処理と競合するため、`.comments.json` は直接編集しない。

## 見た目の確認

出力は機械的に生成されるので、確認は最小にする。`diagram` は、箱どうしや箱と線が重ならないようにスクリプトが配置するため、確認しなくてよい。次のどちらかに当てはまるときだけ、`agent-browser` で幅1280pxのスクリーンショットを1枚撮って見る。

- 手書きのSVGを使う `figure` ブロックを入れたとき
- `warning:` を直した後に、見た目が変わったか不安なとき

```bash
agent-browser open file://$HOME/.cache/visual-html/{slug}.html
agent-browser set viewport 1280 800
agent-browser screenshot --full ~/.cache/visual-html/{slug}.png
```

スマホ幅の確認はしない。崩れが見つかったら、生成したHTMLを手で直さず、specか `assets/dads.css`、`scripts/build_html.py` を直す。

## specの書き方

トップレベルのキーは次のとおり。

| キー | 必須 | 内容 |
| --- | --- | --- |
| `title` | 必須 | 資料の題名 |
| `sections` | 必須 | `heading` と `blocks` を持つセクションの配列 |
| `lead` | 任意 | 1〜2文の要約 |
| `eyebrow` | 任意 | 題名の上に出す資料の種類(「比較メモ」など) |
| `organization`, `meta` | 任意 | ヘッダーの左(組織名や資料種別)と右(日付やバージョン) |
| `meta_list` | 任意 | `[["対象", "…"], ["読者", "…"]]` の組。題名の下に並ぶ |
| `toc` | 任意 | 目次の有無。省略するとセクションが5つ以上のときだけ出る |
| `source_url` | 任意 | 出典URL。あるときだけフッターに出る |
| `lang` | 任意 | 既定は `ja`。英語入力なら `en` |

文字列中では `` `コード` `` と `**強調**` が使える。それ以外のHTMLタグは文字として表示される(実行されない)。

## ブロックの選び方

内容を読んで、最も理解が早くなる表現を選ぶ。

| 内容 | ブロック `type` |
| --- | --- |
| 結論、重要な判断 | `summary`(`items` に文の配列) |
| 結論、重要数値、選択肢、ステータス | `cards`(`label` `value` `unit` `tag` `note` `emphasis`) |
| 比較、API、要件、データ項目 | `table`(`headers` `rows`、先頭列を見出しにするなら `row_headers: true`。数値だけの列は自動で右揃えになる) |
| 構成図、データの流れ、分岐、状態遷移、テーブルの参照関係、担当者をまたぐ業務 | `diagram`(`nodes` `edges`。下の「diagram の書き方」) |
| 一直線の手順、タイムライン、進捗 | `flow`(`items` に `label` `title` `text`。進捗は `state`、現在地は `current: true`、横並びは `orientation: "horizontal"`) |
| 2〜3案を、図や箇条書きごと左右に並べる比較 | `columns`(`items` に `title` `tag` `blocks`) |
| コード、リクエストとレスポンス、修正前と修正後 | `code`(`title` `tag` `text`。`items` に並べると左右に並ぶ) |
| 数値の大小比較 | `bars`(`items` に `label` `value` `display`、基準を下回るものは `tone: "low"`) |
| 内訳つきの数値比較 | `bars`(`series` に内訳の名前を4つまで、`items` に `label` `values`、単位は `unit`) |
| 必ず読んでほしいリスク、未決事項、注意 | `banner`(`kind` は `success` `warning` `error` `info`) |
| 読み飛ばしても本文が通じる補足、前提、例 | `notice`(`title` `text`) |
| 段落 | `text`(注記は `note: true`) |
| 項目の列挙、手順の列挙 | `list`(`items` に文字列、または `text` と入れ子の `items`。番号付きは `ordered: true`) |
| 用語と説明、項目名と値のペア | `description_list`(`items` に `term` と `text`) |
| 原文や発言の引用 | `quote`(`text` に文字列または配列、出典は `source`) |
| 主題の区切り | `divider` |
| 参考資料、成果物、関連ドキュメントの一覧 | `resources`(`items` に `title` `url` `tag` `text` `sub`。`style` は `list` か `frame`) |
| 補足の折りたたみ(1件) | `details` |
| 同種の項目が並ぶ折りたたみ(FAQ、案ごとの詳細) | `accordion`(`items` に `title` と、`text` または `blocks`。最初から開くなら `open: true`) |
| 入力Markdownの原文 | `raw_markdown`(`path`) |
| 上のどれでも表せない図(間取り、座標が意味を持つ図など) | `figure`(`html` にinline SVG、`title` `caption`) |

### diagram の書き方

箱(`nodes`)と矢印(`edges`)だけを書く。座標、大きさ、折り返し、線の経路はスクリプトが計算する。

```json
{
  "type": "diagram",
  "title": "404が記録される場所",
  "nodes": [
    { "title": "WAF", "kind": "info" },
    { "title": "403でブロック", "text": "WAFのログで完結", "kind": "success" }
  ],
  "edges": [
    ["リクエスト", "WAF"],
    ["WAF", "403でブロック", "ルールに一致"],
    ["WAF", "オリジン", "通過"]
  ]
}
```

- `edges` は `[始点, 終点, ラベル]`。箱は `title` で指す。`edges` にしか出てこない箱は自動で作られるので、`text` や `kind` を付ける箱だけを `nodes` に書く。題名が長い箱や同名の箱には `id` を付け、`id` で指す。
- 破線や双方向は `{ "from": "A", "to": "B", "label": "…", "dashed": true, "both": true }` と書く。
- `kind` は `gray`(既定) `info` `success` `warning` `error`。主役の箱だけ `info` にする。色の意味は `text` か `caption` にも書く。
- 箱を担当者やシステムの境界で分けるときは、すべての箱に `lane` を書く(`"lane": "経理"`)。
- テーブル定義は箱に `fields` を書く(`"fields": [["id", "integer", "PK"], ["user_id", "integer", "FK"]]`)。
- 向きは幅に合わせて自動で決まる。指定するときだけ `direction` に `right` か `down` を書く。
- 1つの図の箱は12個くらいまでにする。超えるときは全体の図と部分の図に分ける。

### 書き方の補足

`flow` の手順の番号は、スクリプトが丸の中に自動で振る。`label` は期間、日付、設定値のような番号以外の短い見出しにだけ使い、`"1"` や `"Step 2"` のような番号は書かない(書いても番号と重なるため表示されず、`warning:` が出る)。

`flow` の `state` は `completed`(完了)、`reached`(到達済み)、`editing`(編集中)、`error`(エラー)、`skipped`(スキップ)のいずれかで、番号の下に文字でも表示される。進捗のない単なる手順には付けない。

表のセルなど文字列の中にラベルを置くときは `[[kind|文字]]` と書く(`kind` は `success` `info` `warning` `error` `gray`)。`gray` は「未着手」「対象外」のように良し悪しを伴わない状態に使う。`cards` の `tag.kind` と `resources` の `tag.kind` も同じ値を取る。

`resources` の `url` は `http(s)` かページ内リンクだけがリンクになる。それ以外はリンクにせず `warning:` を出す。

`figure` の `html` には、AIが書いたSVGがそのまま入る。手書きのSVGは同じ内容の `diagram` より数倍長くなるうえ、図の文字にブラウザからコメントを付けると、その文字が表示されなくなる。箱と矢印の図は `diagram`、コードの比較は `code`、左右の比較は `columns` を使い、これらで表せない図だけ `figure` にする。`html` にはユーザーの入力文字列を入れない。色と文字の大きさは `references/dads-design.md` の「手書きSVG」に従い、`<title>` と `<desc>` を付ける。

内容の種類ごとの組み立て方(仕様書、比較、障害報告など)に迷ったら `references/html-patterns.md` を読む。

## 表現の方針

MarkdownをそのままHTMLタグに置き換えただけのものにせず、読む人が短時間で全体像を掴める形にする。

- 冒頭に題名、要約、結論を置く。
- 重要な数値、判断、ステータスはカードや表で見せる。
- 比較は並んだカードか比較表にする。推奨案だけ `emphasis: true` にする。
- 色や記号だけで意味を伝えず、`tag` の文字や `banner` の見出しで「注意」「未確認」と書く。
- 比喩や例え話を使わない。技術・概念・仕組みは実体の名前と役割で直接説明する。
- 絵文字を使わない。ユーザーが明示的に求めた場合だけ使ってよい。
- 入力が日本語なら日本語で出す。英語入力なら英語で出す。
- APIパス、フィールド名、コマンド、ID、エラーコード、MUST/SHOULDなどは正確に残す。識別子は `` `…` `` で書く。
- 推測した内容は「推測」「前提」「未確認」と分かるように書く。
- 空のセクションは作らない。

## デザイン

デジタル庁デザインシステムの色、文字、余白、コンポーネントを使う。具体的な値と規則は `references/dads-design.md`、実装は `assets/dads.css`。

`assets/dads.css` を変えると全ての出力に反映される。見た目を直したいときは、生成したHTMLを手で直さず、`dads.css` かスクリプトを直す。

デザインシステムの更新をこのスキルに取り込むときは、`references/dads-update-guide.md` の手順で進める。

## HTMLの最低条件

- `<!DOCTYPE html>` から始まる完全なHTMLにする(スクリプトが満たす)。
- 外部CDN、Webフォント、画像に依存しない。スクリプトはCSSをHTML内に埋め込む。外部CDNを使わないため、Mermaidも使わない。

## 完了前チェック

- HTMLを `~/.cache/visual-html/` に保存したか(呼び出し元リポジトリ直下やスキルのディレクトリに保存していないか)。
- 結論が冒頭で分かるか。
- 図解や表が少なくとも1つあり、本文より理解しやすくなっているか。
- ステータスや重要度が、色だけでなく文字でも示されているか。
- 仕様やコード識別子を勝手に変えていないか。秘密情報を書いていないか。
- `--source` を付けたとき、原文にない数値や識別子の `warning:` を確認したか。
- フッターの出典は入力のfrontmatterにURLがあるときだけ `source_url` に書く。URLがなければ `source_url` を書かない。
- 最終返答にHTMLのファイルパスやURLを書いていないか。
- 比喩や例え話を使っていないか。
