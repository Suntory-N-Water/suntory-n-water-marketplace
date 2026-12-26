# デザインシステムの更新を取り込む手順

デジタル庁デザインシステム(DADS)の更新をこのスキルに取り込むときの手順と、前回確認した範囲の記録。HTMLを作るだけのときは読まなくてよい。

作業が終わったら、末尾の「確認の記録」を更新する。次回はその日付より後の変更だけを調べればよくなる。

## 手順

### 1. 更新履歴から差分を絞る

https://design.digital.go.jp/dads/updates-code-snippet/ を開き、「確認の記録」の日付より後の「HTML版」の項目だけを拾う。入力フォームやサイトのナビゲーションのように、`dads-design.md` の「使っていない原本のコンポーネント」に挙げたものは対象にしない。

```bash
agent-browser skills get core
agent-browser session id --scope worktree --prefix dads
agent-browser --session <名前> read https://design.digital.go.jp/dads/updates-code-snippet/
```

- `read` の出力には、毎回サイトのメニューが含まれる。必要な節の見出しが分かっているときは `--filter <語>` を付けると短くなる。
- コンポーネントのページには「概要」「使い方」「アクセシビリティ」のタブがあり、使い方のURLは末尾に `usage/` を付ける。「概要」しかないコンポーネント(注釈ブロック、ステップ表示)では404になる。

### 2. 原本のコードを取得する

```bash
git clone --depth 1 https://github.com/digital-go-jp/design-system-example-components-html <作業用の空ディレクトリ>
curl -sfL -o <作業用ディレクトリ>/tokens.css https://raw.githubusercontent.com/digital-go-jp/design-tokens/main/examples/tokens.css
```

`src/components/<名前>/` に、CSS、HTMLの作例、仕様の `.md` がある。CSSだけを見ると、状態ごとのアイコンや読み上げ用の文字を見落とすため、作例のHTMLも読む。

### 3. 過去の生成物で、何に困っているかを調べる

サイトにある部品を順に足すのではなく、実際の使われ方から優先順位を決める。`~/.cache/visual-html/*.json` を読み、次の点を確認する。

- どのブロックが何回使われているか
- `figure` に手書きのSVGやHTMLが入っていないか。入っていれば、専用のブロックにする候補になる
- 生成したHTMLの見た目に、語の途中の折り返し、文字の大きさの不揃い、記号がそのまま出ている箇所がないか

### 4. 変更前のスキルを控える

```bash
cp -R <skill-dir> <作業用ディレクトリ>/skill-old
```

### 5. 実装する

| 変えるもの | ファイル |
| --- | --- |
| 色、余白、コンポーネントの見た目 | `assets/dads.css` |
| ブロックの追加、HTMLの出力 | `scripts/build_html.py` |
| 構成図の配置 | `scripts/diagram.py` |
| ブロックの一覧、書き方 | `SKILL.md` |
| 色とコンポーネントの規則 | `references/dads-design.md` |
| 内容の種類ごとの組み合わせ | `references/html-patterns.md` |
| 書式の見本 | `assets/example-spec.json` |
| 評価用の依頼文 | `evals/evals.json` |

新しいブロックを足したら、`build_html.py` の `RENDERERS` か `render_block` に登録する。原文と照合しなくてよい設定値のキーを足したときは、`NON_TEXT_KEYS` にも加える。

### 6. 検査する

```bash
python3 <skill-dir>/evals/check_diagram_layout.py
python3 <skill-dir>/evals/compare_past_specs.py <作業用ディレクトリ>/skill-old <作業用ディレクトリ>/out
bun run check
```

- `check_diagram_layout.py` は、`diagram.py` を変えたときに実行する。乱数で作った600件の図で、重なりや例外を数える。前回の結果は「確認の記録」にある。
- `compare_past_specs.py` は、過去のspecを変更前と変更後で組み立て、本文と警告の違いを出す。違いが意図したものかを1件ずつ確かめる。
- `bun run check` では、`.dads-u-visually-hidden` の `!important` に対する警告が7件出る。原本に合わせた指定なので直さない。

ブラウザでは次の3つを確かめる。

- 幅1280pxで、文字のはみ出しや不自然な折り返しがないか
- `~/.cache/visual-html/` に出力してサーバー経由で開き、コメント欄を開いて本文が狭くなった状態でも、図の端が切れないか
- 図の中の文字にコメントを付けても、文字が消えないか

`agent-browser screenshot --full` は、縦に長いページで同じ内容が繰り返し写ることがある。そのときは `set viewport` で縦を長くし、スクロールしながら分けて撮る。

### 7. バージョンを上げる

```bash
bun run vb visual-html minor
bun run check
```

`vb` は `.claude-plugin/marketplace.json` と、プラグインの2つの `plugin.json` を書き換える。JSONの配列が1要素ずつの行に展開されるため、続けて `bun run check` で整形する。

## 確認の記録

### 2026-12-26(DADS v2.18.5)

原本のリポジトリは、2026年12月23日のコミット `afa2052` を確認した。

原本のコードと照合したコンポーネントは次のとおり。

| コンポーネント | 読んだファイル(`src/components/` 配下) | 結果 |
| --- | --- | --- |
| ステップ表示 | `step-navigation/` の `step-navigation.css`、`step-navigation.md`、状態ごとの `step-*.html` | 改称、緑の `completed-1`、状態の文字16pxを反映した |
| 注釈ブロック | `notice-block/` の `notice-block.css`、`notice-block.md`、`with-chip-label-in-title.html` | `notice` として追加した。11月18日にHTML版が公開された |
| テーブル | `table/table.css` | 見出しの背景、黒い区切り線、太字の表題、縞、端の影を反映した |
| チップラベル | `chip-label/chip-label.css` | 差がある(下の「反映していない差」) |
| ノティフィケーションバナー | `notification-banner/notification-banner.css` | 差がある(下の「反映していない差」) |
| ディスクロージャー | `disclosure/disclosure.css` | 差がある(下の「反映していない差」) |

アコーディオン、箇条書きリスト、説明リスト、引用ブロック、ディバイダー、リソースリスト、目次、カードは、原本のコードと照合していない。

サイトでは次のページを読んだ。

- トップ、コンポーネント一覧、基本デザイン一覧、ガイダンス一覧、リソース
- お知らせ(コードスニペット)
- 基本デザインの「レイアウト」。`columns` の列の間隔(本文の文字サイズの2倍)の根拠にした
- テーブルの「概要」「使い方」
- 注釈ブロックとノティフィケーションバナーの「概要」。`notice` と `banner` の使い分けの根拠にした
- ステップ表示の「概要」

反映していない差は次のとおり。

- チップラベル: 原本は枠線があり、文字は16px、角丸は8px。スキルの `.tag` は枠線がなく、文字は13px、角丸は4px。
- ノティフィケーションバナー: 原本は枠線が3px、角丸が12px、警告の色が黄色系。スキルの `.banner` は枠線が2px、角丸が8px、警告の色がオレンジ。
- ディスクロージャー: 原本は丸い開閉アイコンを使う。スキルの `details` はブラウザ標準の三角形のまま。

サイトの全文は https://design.digital.go.jp/dads/dads-markdown-20261224.zip でも配布されている。前回は使っていない。ファイル名に日付が入るため、最新のURLは「リソース」のページで確認する。

過去のspecは14件を調べた。`figure` が24回使われ、箱と矢印の図、コードの左右比較、表の定義への書き込み、積み上げの棒が多かったため、`diagram`、`code`、`columns`、`bars` の `series` を追加した。

`check_diagram_layout.py` の結果は、600件のうち線どうしの重なりが3件、横スクロールが1件で、例外、箱どうしの重なり、線が無関係な箱を通る箇所、ラベルの重なりは0件だった。
