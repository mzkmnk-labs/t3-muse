# t3-muse

[![CI](https://github.com/mzkmnk-labs/t3-muse/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mzkmnk-labs/t3-muse/actions/workflows/ci.yml)
[![npm](https://img.shields.io/npm/v/@mzkmnk-labs/t3-muse)](https://www.npmjs.com/package/@mzkmnk-labs/t3-muse)
[![MIT ライセンス](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[English](README.md) | 日本語

T3 Code を Meta Muse から扱うためのコンパニオン。

## はじめ方

自分の Muse に、次の一文を送る:

```text
https://raw.githubusercontent.com/mzkmnk-labs/t3-muse/main/setup.ja.md を読んで、t3-muse をセットアップして。
```

[setup.ja.md](setup.ja.md) は Muse が読むためのセットアップ指示書である。Muse はこれを読んでセットアップを進め、人の操作が必要な場面ではそのつど手を止めてチャットで伝える。送る前に、Mac で T3 Code が動いていて、Node.js 24 以上が入っていることを確かめておく。

次の操作は本人にしかできない。Muse はその場面になると、それぞれを頼んでくる:

- **インストーラーの実行。** Muse に示されたコマンド `npx @mzkmnk-labs/t3-muse install` を、Mac のターミナルで実行する。初回のインストールでは、t3a トークンを発行するか尋ねられる。このトークンは、T3 Code の承認待ち・質問待ちへ自分の回答を中継するためのもので、答えるのは本人である。
- **MCP URL のコピー。** T3 Code の環境設定で T3 Connect を有効にし、T3 Connect 経由で接続しているクライアント (Web アプリなど) から環境の MCP URL をコピーして Muse に渡す。ホストの Mac 上でコピーした URL は LAN アドレスになることがあり、Muse からは届かない。
- **サインインの承認。** Muse がコネクタの OAuth サインインを始めたら、T3 Code のアプリでそれを承認し、アクセスモードを選ぶ。コネクタ経由で Muse ができることは、すべてこのモードが上限になる。

Muse がこれらを代わりに行うことはなく、承認や T3 Code の質問への回答を自分で決めることもない。インストーラーを自分で実行するときは、[手動セットアップ](#手動セットアップ) を参照。

## 構成図

![構成図。ユーザーはチャットで Muse と対話し、Muse は PM として 2 つの経路でタスクを T3 Code に dispatch する。経路1 (操作系・既定): Muse はカスタムコネクタ custom.t3code を通って T3 Connect リレー (HTTPS、OAuth 認可コード＋動的登録、30 日セッション、モード上限あり) に接続し、リレーは環境の公式 MCP サーバー (/mcp) を経由して T3 Code サーバーを操作する。この経路でスレッドの起動・送信・読み取り・一覧を行う。watcher は毎回 MCP で保留中の質問を確認し、ブリッジでの状態取得に失敗したときはスレッド一覧を使う。経路2 (ファイルメールボックス・ブリッジ): Muse がペアデバイス経由で Mac Studio 上のファイルメールボックスにリクエスト JSON を書き、メールボックスが Muse に結果 JSON を返す。bridge.py は inbox をポーリングし、t3r.py、t3w.py、t3a.py に対して許可したコマンドだけ実行する。t3r.py は MCP にない DB 参照を担い、T3 Code 状態 DB を読み取り専用で開く。watcher は 2 分ごとにメールボックス経由で t3r.py の status を取得する。t3a.py はユーザーがチャットで決めた回答だけを、t3 CLI で発行・更新するトークンを使ってループバックの WebSocket で T3 Code の承認待ち・質問待ちへ中継する。承認には --user-approved が必須で、MCP の t3_pending_request は質問への回答のみで承認には答えられないため、この経路を使う。t3w.py は MCP が使えないときのフォールバックで、t3 CLI を通じてスレッド作成・送信を行い、CLI はローカルセッションで T3 Code につながる。T3 Code は DB を読み書きする。別に、メールボックスの restart-trigger に置いたファイルで launchd が番人の restart-bridge.sh を起動し、ブリッジのジョブだけを再起動する。任意の notify.py は T3 のローカル WebSocket でイベントを受け取り、ローカルまたは SSH 経由で musegadget を実行し、スレッド ID を省きタイトル（あれば）を添えた英語の状態通知を送る。Muse は報告前にブリッジと MCP で確認する。](docs/architecture.ja.svg)

ユーザーは製品である Muse と対話し、Muse が PM としてタスクを T3 Code に dispatch する。経路は 2 つある。

**経路1: 操作系 (既定)。** Muse → カスタムコネクタ `custom.t3code` → T3 Connect リレー → 環境の公式 MCP サーバー (`/mcp`) → T3 Code サーバー。リレーは HTTPS で、OAuth 認可コード＋動的登録、30 日セッション、モード上限がある。スレッドの起動・送信・読み取り・一覧はこの経路で行う。watcher は毎回 MCP で保留中の質問を確認し、ブリッジから最新の状態を取得できないときだけ MCP のスレッド一覧を使う。

**経路2: ファイルメールボックス・ブリッジ。** Muse → ペアデバイス経由のファイルメールボックス `~/t3-muse-bridge` → ブリッジデーモン (launchd 常駐、許可リスト制) → 次のツールを実行する:

- `t3r.py`: `statev2.sqlite` を読み取り専用で参照する。watcher はこの `status` をポーリングする
- `t3a.py`: 承認・質問への回答を中継する。中継するのはユーザーがチャットで決めた内容だけで、承認には `--user-approved` が必須
- `t3w.py`: MCP が使えないときのフォールバック

番人の `restart-bridge.sh` は、`restart-trigger` にファイルが置かれるとデーモンを再起動する。

**役割分担の理由。** 公式 MCP の `t3_pending_request` は質問への回答のみで、権限承認には答えられない。そのため承認は `t3a.py` が担う。DB の直接参照は MCP にないため `t3r.py` が担う。

**作業の依頼。** スターターが作業の種類別にモデルと推論強度の希望を聞く。PM は依頼のたびに非公開の設定を `orchestrator_capabilities` と照合する。1 作業・1 PR につき 1 スレッドを使う。修正やレビュー対応は同じスレッドで続け、独立した作業は新規にし、作業が終わったら整理する。

**完了の監視。** Gadget を使わない場合の既定はポーリング。Gadget の到達確認後は watcher を任意で併用できる。以下はポーリングを選んだプロジェクトだけに適用する。dispatch した作業が進行中のあいだ、Muse は watcher の cron を 2 分ごとに動かす。各回はブリッジ経由で `t3r status` を取得して watcher の状態ファイルと比較し、新しい完了、新しい失敗、新しく発生した承認待ち・質問待ちだけを報告してから、見た内容を保存する。watcher は純粋なポーリングで、`t3_thread_wait` を保持しない。cron に渡すプロンプトの雛形と状態ファイルの形式は、T3 Muse PM skill の「Build the watcher」の節にある。

- watcher を生かし続けるのは Muse 自身で、チャットの外に常駐の監視役は置かない。dispatch、follow-up の送信、T3 の状況報告の前に、メインのチャットが watcher が有効か確かめ、無効なら再び有効にして、状態ファイルにまだ載っていないか終了済みの対象スレッドを、実行中・未報告として書き込む。起動直後はまだ run が記録されておらず、status が idle を返すことがある。この印で、watcher がそのスレッドを idle と取り違えないようにする
- 終了を報告済みのスレッドが、follow-up などで再び実行されたら、新しいインカーネーションとして扱う。watcher は報告済みの印を外し、次の完了、失敗、承認待ち・質問待ちを通常どおり報告する
- 完了したスレッドについては、status の `branch` を使い、そのブランチの PR を GitHub で引く
- 状態の読み取りが失敗したとき、または status の source が `legacy` のときは、MCP のスレッド一覧にフォールバックする。両方とも失敗したときは完了や失敗を推測せず、登録済みスレッドの保留確認を続ける
- 毎回 `t3a pending` を読み、status が待機を示さなくても、監視対象のスレッドごとに MCP の `t3_pending_request` を `action: list` で呼ぶ。一覧の各質問を `action: read` で取得し、両経路の結果を `request_id` で突き合わせて各依頼を一度だけ報告する
- MCP が使えないときはブリッジを使い、状態ファイルの `mcp_fallback` に記録する。`t3a` が失敗したときは MCP と status の待ち件数を使う。確認が不完全な回は報告済み ID を削除しない
- 有効な状態一覧があり、何も実行中でなく、何も報告しなかった回を idle と数える。idle が 15 回 (約 30 分) 連続すると watcher は自動で無効になり、Muse の次の確認で再び有効になる。自分の cron を無効にできなかった回は、状態ファイルにその印を残して 1 回だけ知らせ、Muse の次の確認が代わりに無効にする

**任意の [Gadget 通知](docs/gadget-notifications.ja.md)。** 既定では無効。ブリッジは Mac 上で T3 のループバック WebSocket を購読する。`{"sender":"local"}` なら全プロジェクトが対象になり、自分で始めたスレッドでも Muse が起きる。どの方式も `project_id` で 1 件に絞れる。Muse は確認後、報告事項がなければ何も投稿しない。対象内の質問・承認待ちの発生と解決、スレッドの完了・失敗・キャンセルを検知し、切断時は自動再接続して履歴を照合する。Mac 上または SSH 接続先のペアリング済み Gadget が、状態と 1 行のタイトル（あれば）を含む英語の通知で Muse を起こす。通知にはスレッド ID を含めない。通知全体を信頼せず、報告や中継の前にブリッジと MCP で同名の全候補と保留依頼を確認する。任意の watcher は見逃しや MCP だけに現れる質問を補う。Gadget 単独では記録を維持し、watcher を作成・再有効化しない。

要点:

- メールボックス経路では、Mac から Muse へ能動的に接続する手段はない。Muse がペアデバイス経由でファイルを置きに・取りに行く
- ブリッジはネットワークを待ち受けず、メールボックスからは許可リスト (`bridge-ping`、`t3r.py` の読み取り系、`t3w.py` のタスク依頼系、`t3a.py` の回答中継系) 以外は実行しない
- DB への直接アクセスは読み取り専用のみ。T3 への作業依頼は公式 MCP が既定で、MCP が使えないときだけ T3 純正 CLI 経由 (`t3w.py`) を使う。どちらもユーザーの依頼に基づく場合に限る。権限承認への回答は `t3a.py` だけ。T3 の承認待ち・質問待ちへの回答は、ユーザーが決めた場合に限る
- ブリッジは自分自身を再起動できないため、別の launchd ジョブが担当する。`~/t3-muse-bridge/restart-trigger` にファイルを置くと `restart-bridge.sh` が動き、ブリッジのジョブだけを再起動する。ブリッジ本体に `launchctl` の権限は増えない

CI が通り、ユーザーがマージを承認した後、Muse は PR を開いたスレッドの T3 に squash マージを依頼する。Muse 自身の GitHub アクセスではマージしない。

`.github/workflows/` のファイルだけは Muse の GitHub App の権限外のため、専用 PAT 経由で push する。

## Muse スキルの更新

t3-muse のマージやリリースの後に、Muse に「**t3-muse のスキルに更新があるか確認して**」と頼む。T3 Muse PM もずれに気づけば確認を提案する。作業中に配置済みのスキルを書き換えることはない。

更新を適用するには、次の一文を Muse に送る。[T3 Muse Sync](muse/skills/t3-muse-sync/SKILL.ja.md) の導入前にセットアップした環境でも使える。

```text
https://raw.githubusercontent.com/mzkmnk-labs/t3-muse/main/muse/skills/t3-muse-sync/SKILL.ja.md を読んで、t3-muse のスキルを同期して。Sync がなければ追加して。
```

Sync は 4 つのスキルを `main` または指定したリリースの 1 つのコミットと照合する。変更点を要約し、ローカル編集の可能性があれば差分を見せて、置き換える前に確認する。配置先のファイルを SHA-256 で検証し、スキルごとに「最新」「更新済み」「ユーザーの判断が必要」のいずれかを報告する。Mac のブリッジやツールには触れない。

## 現在の構成

| パス | 内容 |
|---|---|
| `bridge/` | Mac 常駐ブリッジ (経路2)。ペアデバイス経由のファイルメールボックスで、許可リストのコマンドだけを実行する。任意で通知も送れる (設計は `bridge/README.md`) |
| `tools/` | Mac 側の自前ツール群で、ブリッジから実行する (経路2)。`t3r.py` は T3 Code の状態 DB を読み取り専用で引く最小リーダー (`schema` / `health` / `status`)。`t3w.py` は MCP が使えないときに T3 純正 `t3 thread` CLI 経由でタスク依頼を行うライター (`start` / `send` / `show` / `list` / `add-project`)。`t3a.py` は T3 の承認待ち・質問待ちへのユーザーの回答を中継する (`issue-token` / `renew` / `pending` / `answer`) |
| `installer/`、`package.json` | npm パッケージ `@mzkmnk-labs/t3-muse`。ブリッジとツールを Mac に導入する、依存パッケージなしの Node CLI (`install` / `status` / `uninstall`) |
| `muse/skills/t3-muse-starter/` | t3-muse をまっさらな状態からセットアップするための Muse 用カスタム skill。ブリッジ、MCP コネクタ、動作確認を扱う。[setup.ja.md](setup.ja.md) で Muse が最初に配置し、最後の手順で PM、Bridge、Sync のスキルを配置する |
| `muse/skills/t3-muse-pm/` | t3-muse を日々運用するための Muse 用カスタム skill。Muse が PM、T3 Code が実装を担当し、dispatch、承認・質問の中継、監視、マージ、保守を扱う |
| `muse/skills/t3-muse-bridge/` | ブリッジを使うための Muse 用カスタム skill。リクエストと返信の形式、許可リストの各コマンドの引数とエラー、デーモンの再起動と止め方を扱う |
| `muse/skills/t3-muse-sync/` | Sync 自身を含む配置済みの Muse スキルを、このリポジトリの正本と照合し、更新・検証する |

## 手動セットアップ

セットアップ中は、その場面になると Muse がインストーラーの実行を頼んでくる。この節は、インストーラーを自分で実行するためのものである。Muse の案内なしに Mac 側を導入・更新するとき、または導入の状態を確かめる・取り除くときに使う。インストーラーが扱うのは Mac 側、つまりブリッジとツールだけである。MCP の接続と skill の配置は引き続き Muse で行うので、導入した後に [はじめ方](#はじめ方) の一文を Muse に送る。

```sh
npx @mzkmnk-labs/t3-muse install            # ファイルの配置、2 つの LaunchAgent の load、動作確認
npx @mzkmnk-labs/t3-muse status             # 状態の報告。トークンの中身は出さない
npx @mzkmnk-labs/t3-muse uninstall          # unload と plist の削除。データは残す
npx @mzkmnk-labs/t3-muse uninstall --purge  # 確認のうえ、2 つのデータフォルダも削除
```

`npm install` の時点では何も動かず、変更はこれらのサブコマンドからだけ起きる。`install` が成功するのは、メールボックス経由の `bridge-ping`、`t3r health`、`t3a pending` がすべて通ったときだけなので、T3 Code が起動していて、承認用トークンがあることが前提になる。

新しいマシンにはトークンファイルがまだない。ターミナルで実行すると、`install` は `No t3a token found. Issue one now? [y/N]` と尋ねる。`y` のときだけメールボックス経由の `t3a.py issue-token` で発行し、`t3a pending` をやり直す。発行した内容 (スコープと 90 日の有効期間)、ファイルの場所、失効の手順を出力するが、トークンの値は出力しない。

それ以外の答えでは何も変わらない。CI やスクリプトなど、標準入力がターミナルでない実行でも何も変わらず、尋ねることもしない。どちらも `install` は終了コード 1 で終わるので、自分でトークンを発行して、もう一度 `install` を実行する:

```sh
python3 ~/t3-muse-tools/t3a.py issue-token
```

トークンが期限切れや失効の場合、`install` は `TOKEN_REJECTED` で止まり、トークンには触れない。既存の資格情報の差し替えは確認 1 回より重い操作なので、尋ねることもしない。`t3a.py renew` で置き換える。

`install` の再実行は安全で、更新もこれで行う。配布ファイルは置き換えるが、トークンと監査用の履歴には触れない。inbox にリクエストが残っている間は、再起動で二重に実行されるため何も変更しない。インストーラーを使わずにファイルを配置する手順は `bridge/README.md` にある。

## 承認と質問への回答

Muse は質問に対してユーザーが決めた回答を、MCP の `t3_pending_request`（`action: respond`）または `t3a.py` で中継できる。権限の承認・拒否を中継できるのは `t3a.py` だけ。`t3a.py` はローカルサーバーのオーケストレーション WebSocket API を使う。セッショントークンの権限は `orchestration:read` と `orchestration:operate` に限る。

```sh
python3 t3a.py issue-token                        # 最初に一度だけ。出力はメタデータのみ
python3 t3a.py renew                              # トークンを置き換える。出力はメタデータのみ
python3 t3a.py pending                            # 人の回答を待っているリクエストをすべて表示
python3 t3a.py answer <request-id> approve --user-approved
python3 t3a.py answer <request-id> deny --user-approved
python3 t3a.py answer <request-id> "青い方を使って"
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
python3 t3a.py issue-token                        # 再発行するときだけ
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
