---
name: managing-git-github-workflow
description: |
  ブランチ作成・コミット・PR作成・PR本文の作成と更新・レビューコメントへの対応・Issue作成を、gitとGitHub CLI(gh、gh stack)で行うスキル。
  PRはgh stackで作り、gh stackが自動で付けるタイトルと本文(HTMLのフッター付き)をgh pr editで書き直す。
  「コミットして」「PRを作って」「PRの本文を書いて/直して」「ブランチを切って」「pushして」「レビューコメントに対応して」「CIを見て」「Issueを立てて」「スタックにして」のような依頼で使う。
  実装を終えてユーザーがコミットやPRまで求めたとき、git commit・gh pr create・gh stackを実行しようとしたときも、実行する前にこのスキルを使う。
allowed-tools: Bash, Read, Grep, Glob
---

# Git・GitHubワークフロー

このスキルは、ブランチ・コミット・PR・Issueをどう作るかの決め事をまとめたものである。`gh`と`gh stack`のフラグは更新で変わるため、細かい使い方は各コマンドの`--help`で確かめる。公式の`gh`スキル(cli/cli)や`gh-stack`スキル(github/gh-stack)が入っていれば、フラグの使い方はそちらに従う。

リポジトリにCONTRIBUTING.md、PRテンプレート、Issueテンプレート、コミットの規約があれば、このスキルよりリポジトリの決め事を優先する。

## 始める前に確かめること

```bash
git status
git branch --show-current
gh repo view --json defaultBranchRef --jq .defaultBranchRef.name
```

- デフォルトブランチへの変更はPRでレビューしてから入れるため、デフォルトブランチにいるときは、コミットする前に作業ブランチを作る。デフォルトブランチに直接コミットするのは、ユーザーにそう頼まれたときだけにする
- 依頼と関係のない変更が作業ツリーにあれば、コミットに含めない。どれを含めるか判断できないときはユーザーに確認する

## ブランチ

ブランチ名は`<type>/<英語のkebab-case>`にする(例: `fix/pagination-duplicates`、`feat/csv-export`)。`type`はコミットの`type`と同じものを使う。

作業ブランチは、そのままPRにできるよう、`git switch -c`ではなく`gh stack init <ブランチ名>`で作る(後述)。

## コミット

### 粒度

レビューする人がコミットごとに差分を読め、問題が見つかったときにそのコミットだけを戻せるよう、1つのコミットには1つの目的だけを入れる。例えば、機能の追加とリファクタリングや、別々の2つの不具合修正は、別のコミットに分ける。

関係のないファイルや秘密情報(`.env`など)が混ざらないよう、`git add .`や`git add -A`は使わず、コミットに入れるファイルを指定する。

### メッセージ

```
<type>(<scope>): <何をどう変えたか>

<変更の理由。件名だけで伝わるなら省く>
```

- `type`: `feat`、`fix`、`refactor`、`perf`、`docs`、`test`、`chore`、`style`
- `scope`: 変更の範囲(パッケージ名、プラグイン名など)。リポジトリの履歴で使っていなければ付けない
- 件名は日本語で、「〜を追加する」「〜を直す」のように、変更後に何が起きるかを書く。「修正」「更新」だけの件名にはしない
- 本文には、差分を読んでも分からない理由や背景を書く。差分を言い換えただけの箇条書きは書かない

書く前に`git log --oneline -10`で、リポジトリの履歴の書き方(`scope`の有無、言語、件名の長さ)を確かめて合わせる。

```bash
git commit -m "fix(api): 記事一覧の並び順にIDを加え、ページの境目で記事が重複しないようにする" -m "公開日時が同じ記事は並び順がクエリごとに変わるため、2ページ目以降に1ページ目の記事が出ていた。"
```

## PRを作る

### gh stackで作る

後から続きの変更を上に積めるよう、PRは`gh stack`で作る。PRが1つだけのときも、1段のスタックとして作る。

```bash
# 1. 作業ブランチを作る(既にあるブランチも、名前を渡せばスタックに取り込める)
gh stack init fix/pagination-duplicates

# 2. 変更をコミットする
git add src/articles.ts src/articles.test.ts
git commit -m "fix(api): ..."

# 3. pushし、レビューできる状態でPRを作る
gh stack submit --auto --open

# 4. 作ったPRの番号を確かめる
gh stack view --json
```

- `--open`を付けないとPRがドラフトになるため、ユーザーがドラフトを求めたとき以外は`--open`を付ける
- 依存する変更を続けるときは、`gh stack add <次のブランチ名>`で上に積み、コミットしてから`gh stack submit --auto --open`を実行する

### 自動で付くタイトルと本文を書き直す

`--auto`で作ったPRには、次のタイトルと本文が自動で付く。

- タイトル: ブランチのコミットが1件ならその件名、2件以上ならブランチ名のハイフンを空白にしたもの(`fix/pagination duplicates`)
- 本文: コミットが1件ならその本文に、`---`と次のHTMLのフッターを付けたもの。2件以上ならフッターだけ

```html
<sub>Stack created with <a href="https://github.com/github/gh-stack">GitHub Stacks CLI</a> • <a href="...">Give Feedback 💬</a></sub>
```

- リポジトリにPRテンプレートがあれば、本文はテンプレートそのものになる(フッターは付かない)

自動で付くタイトルと本文ではPRの目的や確認したことが伝わらないため、PRを作ったらすぐに`gh pr edit`で書き直す。`--body-file`で本文全体を置き換えると、HTMLのフッターも一緒に消える。PRテンプレートがあるときは、テンプレートの見出しに沿って埋める。

```bash
gh pr edit 123 --title "fix: 一覧の2ページ目以降で、1ページ目と同じ記事が出ないようにする" --body-file - <<'EOF'
## Why

...

## What

...

## 確認したこと

...
EOF
```

本文の書き方は [references/pr-body.md](references/pr-body.md) を読んでから書く。

### エージェントから実行するときの注意

`gh stack`は、端末(TTY)から実行されたと判断するとプロンプトや全画面のTUIを開き、入力を待ったまま止まる。エージェントから実行するときは、次の形で実行する。

| 使う | 使わない | 理由 |
|---|---|---|
| `gh stack init <ブランチ名>` | `gh stack init` | ブランチ名を聞くプロンプトが出る |
| `gh stack add <ブランチ名>` | `gh stack add` | 同上 |
| `gh stack submit --auto --open` | `gh stack submit` | PRごとのエディタが開く |
| `gh stack view --json` | `gh stack view` | TUIが開く |
| `gh stack up`、`down`、`top`、`bottom` | `gh stack switch`、`gh stack modify` | メニューかTUIでしか操作できない |

- リモートが複数あるリポジトリでは、`git config remote.pushDefault`が設定されていなければ、`push`・`submit`・`sync`に`--remote <名前>`を付ける
- Stacked PRsが使えないリポジトリでは、`gh stack`が終了コード9で失敗する。そのときは`git push -u origin <ブランチ名>`と`gh pr create --title ... --body-file -`でPRを作り、ドラフトにはしない
- `gh stack`が入っていなければ(`gh stack --help`が失敗する)、ユーザーに`gh extension install github/gh-stack`を案内するか、上と同じく`gh pr create`で作る

### PRを作った後に変更を足す

- 同じブランチにコミットを足したら、`gh stack push`(スタックでないPRなら`git push`)で反映する
- 下の段のPRを直すときは、その変更が上の段のPRの差分に混ざらないよう、下の段に移ってからコミットする。`gh stack down`か`gh stack checkout <ブランチ名>`で移ってコミットし、`gh stack rebase --upstack`で上の段に反映してから`gh stack push`する
- 変更で本文の内容(変更点、確認したこと)が古くなったら、本文も書き直す

### マージ

マージはユーザーが頼んだときだけ行う。スタックのPRは`gh pr merge`ではマージできないので、`gh stack merge <PR番号> --yes`を使う。指定したPRと、その下の未マージのPRがまとめてマージされる。

## レビューとCIに対応する

```bash
# PRの本文、会話のコメント、レビュー、CIの状態
gh pr view 123 --json title,body,comments,reviews,statusCheckRollup

# 差分の行に付いたコメント(gh pr viewでは取れない)
gh api repos/{owner}/{repo}/pulls/123/comments --jq '.[] | {path, line, user: .user.login, body}'

# CIが終わるまで待つ
gh pr checks 123 --watch
```

- 指摘ごとに、直すか、直さない理由を返すかを決める。直したコミットは指摘と対応が分かる単位で作る
- CIが失敗したら、`gh run view <run-id> --log-failed`で失敗したステップのログを読んでから直す

## Issueを作る

```bash
gh issue create --title "..." --body-file - <<'EOF'
...
EOF
```

- リポジトリにIssueテンプレート(`.github/ISSUE_TEMPLATE/`)があれば、その見出しに沿って書く
- 不具合なら、再現手順、期待した動作、実際の動作、確かめた環境を書く。要望なら、困っていることと、なぜ今の機能で足りないかを書く。解決策は案として書き、決まったことのように書かない
- 空の見出しや、埋めていないチェックボックスは残さない

## 画像や動画を添える

UIの変更や再現の様子は、`--attach`で画像や動画を添えられる(`gh pr create`、`gh pr edit`、`gh pr comment`、`gh issue create`など)。`--attach`だけを渡すと、画像や動画は今の本文の末尾に追加される。本文と一緒に渡すときは、本文に`![説明](./before.png)`のように同じパスを書いておくと、その位置がアップロードしたURLに置き換わる。

```bash
gh pr edit 123 --attach './before.png#修正前の一覧画面' --attach './after.png#修正後の一覧画面'
```
