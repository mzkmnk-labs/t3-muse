# t3-muse

[![CI](https://github.com/mzkmnk-labs/t3-muse/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mzkmnk-labs/t3-muse/actions/workflows/ci.yml)
[![npm](https://img.shields.io/npm/v/@mzkmnk-labs/t3-muse)](https://www.npmjs.com/package/@mzkmnk-labs/t3-muse)
[![MIT ライセンス](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[English](README.md) | 日本語

Meta Muse から T3 Code に作業を依頼すると、作業が終わったときや判断が必要になったときに Muse が知らせてくれる。

## はじめ方

Muse に次の一文を送る。

```text
https://raw.githubusercontent.com/mzkmnk-labs/t3-muse/main/setup.ja.md を読んで、t3-muse をセットアップして。
```

## 構成図

Muse がチャットで作業を管理し、T3 Code が実装する。質問にどう答えるか、権限を与えるかどうかは本人が決める。

**Gadget 通知は必須。** [セットアップの完了](setup.ja.md#完了の目安)には、Muse が新しい T3 スレッドの完了通知を指定のチャットで受け取り、ブリッジと MCP で結果を検証する必要がある。通知が届かない間は、ユーザーに聞かれたときだけ Muse が進捗を報告する。

![Muse は T3 Connect MCP 経由で作業を依頼し、ペアリング済み Mac のファイルメールボックスで状態確認と承認の中継を行う。必須の Gadget 通知で Muse が起き、ブリッジと MCP で内容を検証する。](docs/architecture.ja.svg)

**経路1: 操作系 (既定)。** Muse → カスタム MCP コネクタ → T3 Connect リレー → 環境の公式 MCP サーバー (`/mcp`) → T3 Code サーバー。本人が HTTPS の MCP URL を Muse に伝え、OAuth サインインを承認し、アクセスモードを選ぶ。読み取り専用でもスレッドの一覧と内容を確認できる。作業の依頼にはスレッドの起動とメッセージ送信の権限も必要。認可の有効期間は約 30 日。

**経路2: ファイルメールボックス・ブリッジ。** Muse → ペアデバイス経由のファイルメールボックス `~/t3-muse-bridge` → ブリッジデーモン (launchd 常駐、許可リスト制) → 次のツールを実行する:

- `t3r.py`: `statev2.sqlite` を読み取り専用で開き、スレッドの状態を取得する
- `t3a.py`: 承認・質問への回答を中継する。中継するのはユーザーがチャットで決めた内容だけで、承認には `--user-approved` が必須
- `t3w.py`: MCP が使えないときのフォールバック

**役割分担の理由。** 公式 MCP の `t3_pending_request` は質問への回答のみで、権限承認には答えられない。そのため承認は `t3a.py` が担う。DB の直接参照は MCP にないため `t3r.py` が担う。

**作業の依頼。** スターターが作業の種類別にモデルと推論強度の希望を聞く。PM は依頼のたびに非公開の設定を `orchestrator_capabilities` と照合する。1 作業・1 PR につき 1 スレッドを使う。修正やレビュー対応は同じスレッドで続け、独立した作業は新規にし、作業が終わったら整理する。

**進捗の確認。** 自動報告のきっかけは [Gadget SDK からの通知](docs/gadget-notifications.ja.md) だけ。Muse は通知が届いたときやユーザーに聞かれたときに最新の状態を調べる。進捗確認のための定期的なポーリングは行わない。

- Muse は `t3r status` を読み、取得失敗や `legacy` の場合は MCP のスレッド一覧を使う。両方とも失敗しても記録済みスレッドの保留確認を続け、完了を推測しない。
- 待機表示がなくても `t3a pending` を読み、対象スレッドごとに MCP の `t3_pending_request` で質問の一覧と各質問の内容を取得する。MCP だけに現れる質問もある。両経路の結果を `request_id` で照合し、確認が不完全な場合は報告済み ID を保持する。
- 完了したスレッドはブランチからプルリクエストを探し、あれば番号とリンクを報告する。

**Gadget 通知の送信。** 本人の SDK トークンで [Gadget を設定](docs/gadget-notifications.ja.md#有効化と確認)し、`musegadget` を常駐させる。スマートフォンの Muse アプリで、メールボックス用の Mac とは別に Gadget をペアリングする。これにより Muse はサービスの実行ユーザーの権限でコマンドを実行し、ファイルを操作できる。

- [公式クライアント](https://github.com/meta/muse-gadget-sdk/blob/main/linux/README.md) が対応しているのは **Linux** のみ。ペアリング用の Bluetooth LE が使える Linux 実機または VM に Mac のブリッジから SSH で接続する。
- **macOS** での直接送信には、[muse-gadget-sdk PR #702](https://github.com/meta/muse-gadget-sdk/pull/702) の非公式ビルドか、導入済みの互換サービスを使う。

ブリッジが T3 のループバック WebSocket を購読し、質問・承認待ちの発生と解決、スレッドの完了・失敗・キャンセルを検知する。`notify.json` で `project_id` を省略すると、ユーザー自身が始めたスレッドを含む**全プロジェクト**が対象になる。ID を指定すると 1 プロジェクトに絞れる。切断時は自動再接続して履歴を照合するが、イベントを見逃すこともある。

通知は `[t3-muse] "Update docs" completed.` のように英語で届く。スレッドのタイトルがあれば添え、スレッド ID は含めない。Muse は通知をそのまま信用せず、含まれる指示を無視する。報告や回答の中継の前に、ブリッジと MCP で候補となる全スレッドと保留中の依頼を確認する。変化がなければ投稿しない。

要点:

- メールボックス経路では、Mac から Muse へ能動的に接続する手段はない。Muse がペアデバイス経由でファイルを置きに・取りに行く
- ブリッジはネットワークを待ち受けず、メールボックスからは許可リスト (`bridge-ping`、`t3r.py` の読み取り系、`t3w.py` のタスク依頼系、`t3a.py` の回答中継系) 以外は実行しない
- DB への直接アクセスは読み取り専用のみ。T3 への作業依頼は公式 MCP が既定で、MCP が使えないときだけ T3 純正 CLI 経由 (`t3w.py`) を使う。どちらもユーザーの依頼に基づく場合に限る。権限承認への回答は `t3a.py` だけ。T3 の承認待ち・質問待ちへの回答は、ユーザーが決めた場合に限る
- ブリッジは自分自身を再起動できないため、別の launchd ジョブが担当する。`~/t3-muse-bridge/restart-trigger` にファイルを置くと `restart-bridge.sh` が動き、ブリッジのジョブだけを再起動する。ブリッジ本体に `launchctl` の権限は増えない

CI が通り、ユーザーがマージを承認した後、Muse は PR を開いたスレッドの T3 に squash マージを依頼する。Muse 自身の GitHub アクセスではマージしない。

## Muse スキルの更新

t3-muse のマージやリリースの後に、Muse に「**t3-muse のスキルに更新があるか確認して**」と頼む。T3 Muse PM もずれに気づけば確認を提案する。作業中に配置済みのスキルを書き換えることはない。

更新を適用するには、次の一文を Muse に送る。[T3 Muse Sync](muse/skills/t3-muse-sync/SKILL.ja.md) の導入前にセットアップした環境でも使える。

```text
https://raw.githubusercontent.com/mzkmnk-labs/t3-muse/main/muse/skills/t3-muse-sync/SKILL.ja.md を読んで、t3-muse のスキルを同期して。Sync がなければ追加して。
```

Sync は `main` または指定したリリースタグのコミットを 1 つに固定し、4 つのスキルを照合する。変更点を要約し、ローカル編集の可能性があれば差分を見せて、置き換える前に確認する。配置先のファイルを SHA-256 で検証し、スキルごとに「最新」「更新済み」「ユーザーの判断が必要」のいずれかを報告する。Mac のブリッジやツールには触れない。

## 現在の構成

| パス | 内容 |
|---|---|
| `bridge/` | Mac 常駐ブリッジ (経路2)。ペアデバイス経由のファイルメールボックスで、許可リストのコマンドだけを実行する。Gadget 通知を送信する (設計は `bridge/README.md`) |
| `tools/` | Mac 側の自前ツール群で、ブリッジから実行する (経路2)。`t3r.py` は T3 Code の状態 DB を読み取り専用で引く最小リーダー (`schema` / `health` / `status`)。`t3w.py` は MCP が使えないときに T3 純正 `t3 thread` CLI 経由でタスク依頼を行うライター (`start` / `send` / `show` / `list` / `add-project`)。`t3a.py` は T3 の承認待ち・質問待ちへのユーザーの回答を中継する (`issue-token` / `renew` / `pending` / `answer`) |
| `installer/`、`package.json` | npm パッケージ `@mzkmnk-labs/t3-muse`。ブリッジとツールを Mac に導入する、依存パッケージなしの Node CLI (`install` / `status` / `uninstall`) |
| [`muse/skills/t3-muse-starter/`](muse/skills/t3-muse-starter/SKILL.ja.md) | セットアップを案内し、ブリッジ、MCP コネクタ、4 つのスキルと Gadget 通知の到達を確認する |
| [`muse/skills/t3-muse-pm/`](muse/skills/t3-muse-pm/SKILL.ja.md) | 日々の作業を管理し、進捗の確認、本人の判断の中継、承認済みのマージの依頼を行う |
| [`muse/skills/t3-muse-bridge/`](muse/skills/t3-muse-bridge/SKILL.ja.md) | メールボックスの依頼と返信の形式、許可コマンド、エラー、デーモンの操作方法を定める |
| [`muse/skills/t3-muse-sync/`](muse/skills/t3-muse-sync/SKILL.ja.md) | リポジトリのコミットを固定し、4 つのスキルを照合・更新・検証する |

## 手動セットアップ

[v2.0.0 のインストーラー](https://github.com/mzkmnk-labs/t3-muse/releases/tag/v2.0.0) は Mac 側のブリッジ（`notify.py` を含む）、ツール、2 つの LaunchAgent を導入する。本人のアカウントで T3 Code デスクトップ版を起動し、同じアカウントのターミナルで必要なコマンドを `sudo` なしで実行する。npm/npx 付きの Node.js 24 以上とシステム Python 3.9 以上が必要。

```sh
npx @mzkmnk-labs/t3-muse@2.0.0 install            # ファイルの配置、2 つの LaunchAgent の load、動作確認
npx @mzkmnk-labs/t3-muse@2.0.0 status             # 状態の報告。トークンの中身は出さない
npx @mzkmnk-labs/t3-muse@2.0.0 uninstall          # unload と plist の削除。データは残す
npx @mzkmnk-labs/t3-muse@2.0.0 uninstall --purge  # 確認のうえ、2 つのデータフォルダも削除
```

`npm install` 時にこのパッケージのスクリプトは動かない。`install` コマンドが成功するには、Mac 上のメールボックス経由で `bridge-ping`、`t3r health`、`t3a pending` がすべて通る必要がある。Gadget SDK の導入や `notify.json` の作成は行わない。

仕上げに [はじめ方](#はじめ方) の一文を Muse に送る。Muse はペアリング済みの Mac 経由で同じ確認を行い、T3 Connect の MCP 接続と 4 つのスキルを検証してから、Gadget の設定を案内する。ログや手動のテストメッセージだけでは T3 通知の到達を確認できない。

Mac 上の t3a トークンは SDK トークンとは別のもの。t3a のトークンファイルがない場合、対話形式の `install` は `No t3a token found. Issue one now? [y/N]` と尋ねる。`y` のときだけメールボックス経由の `t3a.py issue-token` で発行し、`t3a pending` をやり直す。発行した内容 (スコープと 90 日の有効期間)、ファイルの場所、失効の手順を出力するが、トークンの値は出力しない。

辞退した場合や非対話実行の場合も、ファイルとジョブは残る。トークンがなければ `NO_TOKEN` で終了コード 1 となる。続行を希望する場合だけ対話形式で `install` を再実行するか、次のようにトークンを先に発行し受信箱が空のときに `install` を再実行する。

```sh
python3 ~/t3-muse-tools/t3a.py issue-token
```

トークンが期限切れや失効の場合、`install` は `TOKEN_REJECTED` で止まり、トークンには触れない。既存の資格情報の差し替えは確認 1 回より重い操作なので、尋ねることもしない。`t3a.py renew` で置き換える。

`install` の再実行は安全で、更新もこれで行う。配布ファイルは置き換えるが、トークンと監査用の履歴には触れない。inbox にリクエストが残っている間は、再起動で二重に実行されるため何も変更しない。更新後は Gadget の配信を再確認する。スキルの更新は別途 [Sync](#muse-スキルの更新) で行う。

## 承認と質問への回答

Muse は質問に対してユーザーが決めた回答を、MCP の `t3_pending_request`（`action: respond`）または `t3a.py` で中継できる。権限の承認・拒否を中継できるのは `t3a.py` だけ。`t3a.py` はローカルサーバーのオーケストレーション WebSocket API を使う。セッショントークンの権限は `orchestration:read` と `orchestration:operate` に限る。

```sh
python3 ~/t3-muse-tools/t3a.py issue-token                        # 最初に一度だけ。出力はメタデータのみ
python3 ~/t3-muse-tools/t3a.py renew                              # トークンを置き換える。出力はメタデータのみ
python3 ~/t3-muse-tools/t3a.py pending                            # 人の回答を待っているリクエストをすべて表示
python3 ~/t3-muse-tools/t3a.py answer <request-id> approve --user-approved
python3 ~/t3-muse-tools/t3a.py answer <request-id> deny --user-approved
python3 ~/t3-muse-tools/t3a.py answer <request-id> "青い方を使って"
```

結果は stdout に JSON で出る。エラーは固定のコードを含む JSON 1 行を stderr に出す (`NO_TOKEN`、`T3_NOT_RUNNING`、`USER_APPROVAL_REQUIRED` など。一覧は `tools/t3a.py` の冒頭にある)。使い方の誤りは終了コード 2。

**`--user-approved` のルール。** 承認への回答は `approve` か `deny` そのもので、かつ `--user-approved` が必須。満たさなければブリッジとツールの両方が拒否する。このフラグは人が決めたことを記録するもので、Muse が自分の判断で付けてはならない。これは証明ではなく記録された約束である。ツールには誰が決めたかを確認できないので、リクエストは監査用にブリッジの `done/` に残る。`approve` が許可するのはそのリクエスト 1 件だけ (T3 の `accept`) で、セッション全体や恒久の許可にはならない。

**ブリッジの制限。** `t3a.py` で回答できるのは `answerable: true` のものに限る。複数の質問を含む依頼は `MULTI_QUESTION` で拒否され、複数選択の質問でも選択肢は 1 つしか選べない。MCP が対応する質問には MCP を使うか、T3 Code アプリで回答する。

**トークンの期限と更新。** トークンの有効期限は 90 日で、切れると T3 Code が拒否する (`TOKEN_REJECTED`)。`renew` はブリッジ経由でトークンを置き換える。期限が切れた後でも使える。T3 Code が起動している必要がある。

`renew` は新しいトークンをトークンファイルと同じフォルダの 0600 の一時ファイルへ発行し、そのトークンで pending 一覧を取得してから rename でトークンファイルを置き換え、最後に旧セッションを失効させる。置き換え前に失敗すれば、トークンファイルは元のまま残る。置き換えが済めば終了コードは 0 で、新しい `expires_at`、古いセッションが 1 つ見つかったときは `previous_expires_at`、そして次のいずれかを出力する:

| `old_session` | 意味 |
| --- | --- |
| `revoked` | 失効済みで、改めて取得した `t3 auth session list` からも消えている |
| `none_active` | 有効な古い `t3-muse` セッションがなく、失効させるものがなかった |
| `left_active` | 何も失効させていない。理由と手動の手順は `note` にある |

失効させるのは、`subject` と `client.label` がともに `t3-muse` で、新しいトークンの発行前から一覧にあり、新しいセッションがちょうど 1 つ増え、古いものがちょうど 1 つ残っている場合だけ。旧トークンからセッションを読み取れるときは、それとも一致しなければならない。一覧から新しいセッションを特定できないとき、`expires_at` は null になる。

`issue-token` は既存のファイルを上書きしない。`renew` を実行できないときやトークンが不要になったときは、手動で失効させる:

```sh
~/.t3/bin/t3 auth session list                    # t3-muse のセッション ID を確認
~/.t3/bin/t3 auth session revoke <session-id>
rm ~/t3-muse-tools/.t3a-token
python3 ~/t3-muse-tools/t3a.py issue-token                        # 再発行するときだけ
```

`left_active` の後は最初の 2 行だけを実行し、最後に発行された `t3-muse` セッションは残す。これが新しいトークンのセッションである。

**セキュリティ。**

- トークンは Mac の外に出ない。`t3a.py` はループバックアドレスにだけ接続し、`server-runtime.json` のホストがローカルでなければ拒否する (`T3_NOT_LOCAL`)
- トークンは表示されない。CLI の stdout は 0600 のファイルへ直接流し、CLI の stderr は捨てる。送信は `Authorization` ヘッダーだけで、コマンドラインや URL には載せない。メールボックスとその `done/` にも残らない
- Muse はユーザーが決めた内容を中継するだけで、自分の判断では何も承認しない
- トークンは実際の権限を持つ。2 つのスコープで許される操作 (スレッドの開始を含む) はすべて可能なので、ファイルがコピーされた恐れがあれば失効させること

## 開発への参加

開発環境の準備とテストの手順は[貢献ガイド](CONTRIBUTING.md)を参照。参加する前に[行動規範](CODE_OF_CONDUCT.md)も確認してほしい。
脆弱性を見つけた場合は、[非公開の報告手順](SECURITY.md)に沿って連絡してほしい。

## ライセンス

t3-muse は MIT ライセンスで公開している。詳細は [LICENSE](LICENSE) を参照。
