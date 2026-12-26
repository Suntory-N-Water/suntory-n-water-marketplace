# デザインシステムの更新手順

デジタル庁デザインシステム(DADS)の更新をvisual-htmlに反映する手順と、過去の対応記録。HTMLを作成するときは読まなくてよい。

作業後は「対応記録」に追記する。次回は最新の記録より後の変更だけを確認する。

## 手順

### 1. 更新内容を確認する

[コードスニペットの更新履歴](https://design.digital.go.jp/dads/updates-code-snippet/)を開き、最新の対応記録より後に更新された「HTML版」の項目を確認する。`dads-design.md` で実装対象外としたコンポーネントは確認しなくてよい。

```bash
agent-browser skills get core
agent-browser session id --scope worktree --prefix dads
agent-browser --session <セッション名> read https://design.digital.go.jp/dads/updates-code-snippet/
```

- `read` の出力にはサイトのメニューも含まれる。特定のセクションだけを読むときは `--filter <キーワード>` を付ける。
- コンポーネントの「使い方」ページのURLは、末尾が `usage/` になる。「概要」ページしかないコンポーネントでは404になる(注釈ブロック、ステップ表示)。

### 2. 公式のソースコードを取得する

```bash
git clone --depth 1 https://github.com/digital-go-jp/design-system-example-components-html <作業ディレクトリ>/html-components
curl -sfL -o <作業ディレクトリ>/tokens.css https://raw.githubusercontent.com/digital-go-jp/design-tokens/main/examples/tokens.css
```

`src/components/<コンポーネント名>/` のCSS、HTML、Markdownを読む。状態別のアイコンやスクリーンリーダー用のテキストはHTMLにしか書かれていない。

### 3. 過去に生成したHTMLの問題点を調べる

`~/.cache/visual-html/*.json` と生成済みのHTMLから、次の点を確認し、対応の優先順位を決める。

- ブロックごとの使用回数
- `figure` に書かれたSVGやHTMLの内容(同じ用途が多ければ、専用のブロックを追加する)
- 表示崩れ(単語の途中での改行、文字サイズの不統一、Markdown記法の未変換など)

### 4. 変更前のスキルをコピーする

手順6の比較で使う。

```bash
cp -R <skill-dir> <作業ディレクトリ>/skill-old
```

### 5. 実装する

| 変更内容 | ファイル |
| --- | --- |
| スタイル | `assets/dads.css` |
| ブロックの追加、HTMLの出力 | `scripts/build_html.py` |
| `diagram` のレイアウト | `scripts/diagram.py` |
| ブロックの一覧と書き方 | `SKILL.md` |
| 色やコンポーネントのルール | `references/dads-design.md` |
| 用途別の構成例 | `references/html-patterns.md` |
| specのサンプル | `assets/example-spec.json` |
| 評価用プロンプト | `evals/evals.json` |

ブロックを追加したら、`build_html.py` の `RENDERERS` または `render_block` に登録する。`--source` のチェック対象から除外するキーは `NON_TEXT_KEYS` に追加する。

### 6. テストする

```bash
python3 <skill-dir>/evals/check_diagram_layout.py
python3 <skill-dir>/evals/compare_past_specs.py <作業ディレクトリ>/skill-old <作業ディレクトリ>/out
bun run check
```

- `check_diagram_layout.py`: ランダムに生成した600件の図で、ノードやラベルの重なり、例外の件数を集計する。`diagram.py` を変更したときに実行する。
- `compare_past_specs.py`: 過去のspecから変更前後のHTMLを生成し、本文と警告の差分を表示する。意図しない差分がないかを確認する。
- `bun run check`: `.dads-u-visually-hidden` の `!important` に対して警告が7件出るが、公式のCSSと同じ指定なので対応不要。

ブラウザでは次の点を確認する。

- 幅1280pxで表示崩れがない
- コメントパネルを開いても `diagram` が途中で切れない(`~/.cache/visual-html/` に出力し、ローカルサーバー経由で開く)
- `diagram` 内のテキストにコメントを付けられる

縦に長いページでは、`agent-browser screenshot --full` の画像に同じ内容が繰り返し写ることがある。その場合は、スクロールしながら分割して撮影する。

### 7. バージョンを上げる

```bash
bun run vb visual-html minor
bun run check
```

`vb` を実行すると `plugin.json` のフォーマットが崩れるため、続けて `bun run check` を実行する。

## 対応記録

### 2026-12-26: v2.18.5

確認したコミットは [`afa2052`](https://github.com/digital-go-jp/design-system-example-components-html/commit/afa20527ceb1f60ac40e5165c5acfe08f64a9729)(2026年12月23日)。

#### 確認したソースコード

| コンポーネント | ファイル(`src/components/` 以下) | 対応 |
| --- | --- | --- |
| ステップ表示 | `step-navigation/step-navigation.css`、`step-navigation.md`、`step-*.html` | 名称、完了状態の色、状態ラベルの文字サイズを変更 |
| 注釈ブロック | `notice-block/notice-block.css`、`notice-block.md`、`with-chip-label-in-title.html` | `notice` ブロックを追加 |
| テーブル | `table/table.css` | ヘッダーの配色、ストライプ表示、横スクロール時のシャドウを追加 |
| チップラベル | `chip-label/chip-label.css` | 未対応 |
| ノティフィケーションバナー | `notification-banner/notification-banner.css` | 未対応 |
| ディスクロージャー | `disclosure/disclosure.css` | 未対応 |

アコーディオン、箇条書きリスト、説明リスト、引用ブロック、ディバイダー、リソースリスト、目次、カードのソースコードは確認していない。

#### 確認したページ

- トップ、コンポーネント一覧、基本デザイン一覧、ガイダンス一覧、リソース
- お知らせ(コードスニペット)
- 基本デザイン: レイアウト
- テーブル: 概要、使い方
- 注釈ブロック、ノティフィケーションバナー、ステップ表示: 概要

#### 公式との差分(未対応)

| コンポーネント | 公式 | visual-html |
| --- | --- | --- |
| チップラベル | 枠線あり、文字16px、角丸8px | 枠線なし、文字13px、角丸4px |
| ノティフィケーションバナー | 枠線3px、角丸12px、警告は黄色 | 枠線2px、角丸8px、警告はオレンジ |
| ディスクロージャー | 円形の開閉アイコン | ブラウザ標準の三角アイコン |

#### 追加したブロック

過去のspec 14件で `figure` が24回使われていた。用途は構成図、コードの比較、ER図、積み上げ棒グラフなどだったため、`diagram`、`code`、`columns` と、`bars` の `series` を追加した。

#### テスト結果

`check_diagram_layout.py` では、600件のうちエッジ同士の重なりが3件、横スクロールが1件あった。例外と、ノードやラベルの重なりは0件。

#### 参考

ドキュメント全文のMarkdown版が[リソース](https://design.digital.go.jp/dads/resources/)ページで配布されている(今回は未使用)。
