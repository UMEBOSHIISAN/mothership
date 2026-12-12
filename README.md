# Mothership

> 公開済みの最新prereleaseは`v0.5.0.dev1`（2026-12-04公開、Core `0.5.0.dev1`、companion `0.3.0.dev1`、adapters `0.1.0.dev1`、Release asset 7点）です。
> 前のprereleaseは`v0.5.0.dev0`、安定版は`v0.4.2`です。隔離した1件の実証は一般運用の保証ではありません。

[English](README.en.md) · [v0.5.0.dev1 開発版](https://github.com/UMEBOSHIISAN/mothership/releases/tag/v0.5.0.dev1) · [v0.5.0.dev0 開発版](https://github.com/UMEBOSHIISAN/mothership/releases/tag/v0.5.0.dev0) · [v0.4.2 安定版](https://github.com/UMEBOSHIISAN/mothership/releases/tag/v0.4.2) ·
[CI](https://github.com/UMEBOSHIISAN/mothership/actions)

<p align="center">
  <img src="assets/mothership-banner.png" alt="海流を進む版画調のMothershipクジラ" width="100%">
</p>

> 使うAIが変わっても、仕事の主導権は手元に。
>
> 人間が全部を抱えず、AIにも全部を明け渡さない。

Mothershipは、人間とAIが仕事を分け合うために、任せる操作を事前に固定し、
人間の判断と結び付ける、オープンソースの中核実装です。
判断・権限の使用・実行報告・独立した結果確認を、それぞれ別の記録として扱います。

伸ばしているのは、**別のAIや担当者に引き継いでも、「何を任せたか」「何が報告されたか」
「何が独立確認され、何がまだ不明か」を取り違えずに読めること**です。
操作別の承認や署名付きReceiptには既存OSSがあります。Mothershipは既存hostの承認UI・
実行環境を活用し、この受け渡しと結果の読み取りに集中します。
[類似OSS・標準との責務比較（2026-10-13）](docs/ecosystem-position.md)に、重なる機能と制約を整理しています。

現在の参照対象はGitHub PRのマージ（`github.merge_pr`）です。管理するのは構成した操作経路です。
引き継ぐのは判断材料と操作の記録です。liveな `MergeReviewSession` はプロセスに所属し、
コピー・復元できません。記録の共有が、別の担当への実行権限の移送を意味することはありません。

## 結果の読み方

保存物から、実行側の報告・独立観測・不明点・次の確認先を分けて読みます。
まずは次の3例を見ると、`success`や終了コードだけで完了と判断しない理由が分かります。

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/readme/ja/saved-result-reading-poster.png">
    <source media="(max-width: 600px)" srcset="assets/readme/ja/saved-result-reading-poster.png">
    <img src="assets/readme/ja/saved-result-reading.gif"
         alt="合成保存物3例。成功報告だけ、Receipt成功と独立観測UNKNOWN、不整合による拒否を分け、次に読む記録を示す。" width="100%">
  </picture>
</p>

`case-02`・`03`・`06`を説明する図解です。実GitHub操作・人の承認・現在状態・Harness受入の証拠ではありません。
静止ポスターも同じ3例を示します。[既存6ケースを試す](examples/saved-results/README.md)。

<details>
<summary>合成bundleの出力を読む：承認・権限使用・報告・独立確認</summary>

たとえば、`example/repo` のPR #7について、承認・consume・実行成功の記録があり、
独立確認の記録はまだないとします。現行の `inspect --human` に合成bundleを渡した出力の抜粋です。
実際のGitHub操作や出所認証を示すものではありません。

```text
provided records (caller-reported)
approval: recorded (approve)
authority use: recorded (consume event in provided records)
receipt: SUCCESS (executor report; independent confirmation is separate)
verification: missing
missing: verification
conclusion: executor-reported success only
inspection scope (structural only)
provenance: caller-attested
source: source-unverified
authority: false (this inspection grants no execution permission)
source authenticated: false
external effect verified: false (this inspection does not observe external state)
next read-only check: inspect an existing independent Verification record for this action, if one exists
recovery: no re-execution; no reconsume
```

このbundleでは「実行側から成功報告あり、独立確認の記録は未提供」と読めます。
記録がないことは、独立確認が行われなかった証拠ではありません。
`SUCCESS`だけで確認済みと扱わず、対応する既存の独立確認記録があれば、その対応を確認します。
記録同士の整合性を調べることと、記録の発生元や現在の外部状態を認証することは分けて扱います。
実際の公開結果は、後半の[PR #18の一例](#公開結果の一例)に分けています。

</details>

## クイックスタート

受け取った形式に合わせて入口を選びます。ファイルを相互変換したり、欠けた記録を補ったりする必要はありません。

| 手元にあるもの | 読む入口 | 分かること |
| --- | --- | --- |
| 参照consumerの `result.jsonl` | `inspect-result --human` | 実行報告・Receipt・独立観測・未提供の記録 |
| export済みevidence bundle | `inspect --human` | 含まれるrequest・判断・consume・結果の対応 |
| Harnessから始める明示handoff | [明示handoffの手順](docs/thin-harness-handoff.md) | 既定の合成経路と、隔離した1件の実接続結果 |

読むだけで実行権限は作られません。Harness候補はbundleを保持する経路で、`result.jsonl`とは別です。

2026-10-26には、`4b2b7a2`の3wheelを新しいvenvへ導入し、既存21テスト（入力読取3回帰を含む）と
Harnessの合成4ケース、保存証跡の別プロセス再読を確認しました。大きな実worktreeの読取も、導入版で確認しています。
[導入した版と検証範囲](docs/thin-harness-handoff.md#installed-offline-check-2026-10-26)を参照してください。
合成入力・模擬通信と読取専用の実測であり、実canary・人の受入・公開mirrorの検証とは別です。
[2026-10-24の旧pinによる確認](docs/thin-harness-handoff.md#installed-offline-check-2026-10-24)も再現用に保持しています。

2026-10-29には、明示的なHarness→Mothership経路で[隔離PR #70](https://github.com/UMEBOSHIISAN/mothership/pull/70)を
専用の非mainブランチへ1回マージしました。実行側のReceiptは`SUCCESS`、別のtokenless readbackは
`CONFIRMED`で、保存物を別プロセスから再読しました。公開GitHubで確認できるのはPRのマージと
merge commitの親関係です。承認・consume・Receipt・Verificationの記録は非公開で、公開物だけで
再現・出所認証できるという主張ではありません。[実証の範囲](docs/thin-harness-handoff.md#bounded-live-canary-2026-10-29)を参照してください。
PR本文には実行前の保留記述が残っています。後日の実行記録との時点差と、公開情報で確認できる範囲は上記の実証記録に明記しました。
統合後の`58612da`から3つのwheelを隔離導入し、保存結果の既存6ケースをオフラインで確認しました。
2026-11-06には当時の固定候補`f37c24a`でも3つのwheelを隔離導入し、`pip check`、同じ6ケース、
保存物hashの一致・不一致、理由付き拒否を確認しました。旧pinの検証結果とは区別します。
実証に用いたsource candidateと、後からmainへ取り込まれた版は区別します。通常設定、公開mirror、
人の使いやすさ、Harness CI、医療用途の受入はこの1件では確認していません。

### 保存済みの結果を読む

最初の読み取り経路は、呼出し元が保持・exportした既存の記録をターミナルで読む方法です。
Python 3.12以上と、同じcheckoutのCore・companion・adaptersが必要です。
公開済みwheelを使う場合は、[導入ガイドのwheel手順](docs/installation.md#wheel-install)（dev1・dev0）を使います。
sourceから同じ3 packageを構築して過去の候補を再現する場合は、
[host adapter guideの固定source setup](docs/host-adapters.md#try-the-current-candidate)に記録されたSHAを使います。
公開済みの[v0.5.0.dev0 prerelease](https://github.com/UMEBOSHIISAN/mothership/releases/tag/v0.5.0.dev0)のreaderは、
legacy/v1形式、期待する操作digest・入力bytesのSHA-256照合、拒否理由の限定表示に対応します。
[3-wheelの導入手順](docs/installation.md#wheel-install)には、公開assetの正確なwheel名と照合手順があります。
Release assetの`SHA256SUMS`は3 wheelと3 sdistの一覧です。リポジトリrootの同名ファイルは追跡source filesの一覧で、配布wheelの照合には使いません。
dev1のreaderは、dev0の機能に加えて次を表示します。`--human`出力のtarget行に`expected_base_sha`を表示します（#86）。実行記録がない保存結果では、旧形式でもbindingを`not supplied`と表示します（#87）。不完全な保存結果ごとに、結論と次の確認先を示します（#88）。`reconciliation_required`でReceiptがない場合は、attempt記録の追跡手順を示します（#89）。Receipt `FAILED`とVerification `CONFIRMED`の組を区別する結論文は、[saved-resultsの読み方](examples/saved-results/README.md)を参照してください（#90）。
request binding台帳記録、base commit SHAを含む新規merge操作、PUT直前の期限再検査もdev1の追加で、dev0には含まれません。
過去再現用の旧pinは別に保持しています。

コマンド: `mothership-evidence inspect --human < existing-bundle.json`

`existing-bundle.json`は、呼出し元がすでに保持・exportしたevidence bundleです。
このコマンドがファイルや実行記録を生成するわけではありません。
閲覧はオフラインで、承認・実行・権限の再使用を行いません。欠けている記録は欠落のまま扱います。
sidecarの照合や明示的なreadbackは、[詳しい読み取り手順](#結果閲覧と明示的なreadback)を参照してください。

参照consumerの`--save-result`で保存した`result.jsonl`は別形式です。公開済み `v0.5.0.dev0` のreaderでは、
`mothership-evidence inspect-result --human < result.jsonl`で読みます。
保存された実行報告・Receipt・独立観測を分け、承認やconsumeは「この保存形式には未提供」と表示します。
requestや欠けたReceiptを後付けせず、入力内のpathも読み込みません。

<details>
<summary>互換性・期待digest・拒否理由・Node診断の詳細</summary>

このcheckoutの新しい保存形式では、実行報告と確認結果に操作ID・digestを付け、別操作の報告が混ざれば拒否します。
旧形式も読めますが、報告行は位置だけの対応です。IDの一致は出所認証や完了の証明ではありません。
新形式には同じ更新版のreaderが必要です。[新旧形式の対応](docs/host-adapters.md#saved-result-format-compatibility)を確認してください。
確認したい操作のdigestを依頼・レビュー時から別に保持している場合は、
`inspect-result --human --expect-action-sha256 "$expected_action_sha256" < result.jsonl`
で照合できます。別操作や操作情報のない入力は、説明を出さず拒否します。
期待値を検査対象ファイル自身から取って済ませず、元の依頼に保持した値を使ってください。
一致してもUNKNOWNはUNKNOWNのままで、出所・鮮度・同じ操作内の証拠差替えは保証しません。
[期待する操作との照合](docs/host-adapters.md#check-the-expected-operation)を参照してください。

同じ操作の保存物同士を取り違えないためには、引き渡し時に別に保持した保存ファイル全体のSHA-256も照合できます。
2026-11-06以後の固定sourceでは `--expect-input-sha256 "$expected_input_sha256"` を上のコマンドへ追加します。
改行・空白を含む元のbytesが異なる場合や、末尾の記録が欠けた場合は説明を出さず拒否します。
受け取ったファイルから期待値を取り直して通すのではなく、渡す時点で保持した値を使います。
一致は送信者認証・鮮度・完了の証明ではなく、既定出力とUNKNOWNの意味は変わりません。
公開済み `v0.5.0.dev0` と2026-11-06の固定導入pin `f37c24a`には含まれます。
旧baseline `58612da`、それ以前のpin、旧公開版v0.4.2／v0.4.3.dev0には含まれません。
[保存物そのものの照合と導入範囲](docs/host-adapters.md#check-the-exact-saved-input)を参照してください。

拒否理由と次のread-only checkだけを確認したい場合は、同じ固定sourceで
`--explain-error`を明示し、stderrをstdoutと分けて保存します。

コマンド: `mothership-evidence inspect-result --human
--expect-action-sha256 "$expected_action_sha256"
--explain-error < result.jsonl 2> rejection.json`

stderrが書き込み可能な拒否時の`rejection.json`は、固定schema `mothership.saved-result-rejection.v0` の1行JSONです。
`code`（固定された理由）と`next_read_only_check`、`accepted_result: false`、
`authority: false`、`source_authenticated: false`、`external_effect_verified: false`、
`recovery: "no re-execution; no reconsume"`だけを示し、入力のidentity・digest・pathや生の例外を含みません。
拒否は従来どおりexit `2`で受理済みの結果を出さず、標準出力の途中出力があれば採用せず破棄します。
受理時のstdout/stderr、既定のJSON/`--human`表示、statusは変わりません。
このオプションは公開済み `v0.5.0.dev0`、2026-11-06の固定pin `f37c24a`、旧baseline `58612da`に含まれ、
それ以前のpinや旧公開版v0.4.2／v0.4.3.dev0には含まれません。
既存pinと6ケースguideの入力・手順はそのままです。
[保存物を受け取る人向けの6ケースと手順](examples/saved-results/README.md)では、
producerを動かさずに、合成の保存物を固定readerで読めます。正答表は回答後に照合します。
[同一checkoutでの保存→閲覧のオフライン例](docs/host-adapters.md#saved-reference-results)を参照してください。
v1と期待digest照合は公開済み `v0.5.0.dev0` に含まれます。
旧公開版v0.4.2／v0.4.3.dev0や、6ケース受入ガイドの旧pinには含まれません。

更新した同一checkoutのPython ownerとNode clientでは、`sessionDiagnostics: true`を
明示すると、停止段階・不明点・次の確認先をNode側でも読めます。
[合成ターミナル例と互換性](docs/host-adapters.md#node-session-diagnostics)を参照してください。
既定は従来のエラー形式です。PR #45／#49の旧pinにはNode転送がなく、OpenClaw／Lobsterの
画面への転送や実運用の受入を示すものではありません。

</details>

### Coreの境界をオフラインで試す

Python 3.12以上とソースcheckoutを使い、[clone手順](docs/installation.md#clone-first-install)で取得した
リポジトリのルートで実行してください。次の手順はCoreだけを導入するオフライン例です。
上の結果閲覧には、別途adaptersを含む3パッケージのsetupが必要です。

<!-- quickstart:start -->
```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
python examples/authority_core_walkthrough.py
mothership verify
```
<!-- quickstart:end -->

`python examples/authority_core_walkthrough.py`は、外部通信や認証情報を使わず、
操作の固定、表示の導出、合成した承認記録、一度だけのconsume、二度目の取り出し拒否を確認します。
これは人間の承認ceremonyや本人認証ではありません。GitHubを変更せず、executorや確認系も起動しません。

`mothership verify`は、同梱resource inventory、schema、registry、fixture、digestを
オフラインで検査します。host、外部環境、インストール済みの全コードの安全性を検査するものではありません。

`mothership demo`はlegacy 0.2のsyntheticなprotocol-composition demoです。
Authority Coreの証明でも、agent実行、人間の承認、実タスク完了の証拠でもありません。
現在のAuthority Coreを体験する入口ではありません。

## 現在の制約

AIチャットアプリや完成済みの業務システムではありません。
モデル実行、本人認証、業務システムへの接続、実行・結果確認の処理は別途構成します。
明示的に呼び出す読み取り専用のGitHub観測CLIは提供します。
各host entry pathが同じ操作・期限・host contextを照合する
[portable action review API](docs/action-review.md) と、8つのbounded routeの
実装・local checks・qualification limitを整理した
[integration catalog](docs/integrations.md)、実装方法をまとめた
[host adapter guide](docs/host-adapters.md) を追加しています。

### 公開dev0とdev1の範囲

次の表は、公開済みdev0・dev1のwheelの差分です。

* **保存結果reader:** 公開dev0はlegacy/v1を読み、期待するaction/input SHA-256を照合します。
  拒否理由も限定表示します。公開済みdev1はこの機能を維持したうえで、target行の`expected_base_sha`表示（#86）、旧形式を含む`not supplied`表示（#87）、不完全な結果ごとの結論と次の確認先（#88）、attempt記録の追跡手順（#89）、Receipt `FAILED` + Verification `CONFIRMED`の区別（#90）を追加しています。
  digest一致は出所・鮮度・完了の認証ではありません。
* **review記録:** dev0はlive Sessionでrequestを保持し、応答を照合します。
  request bindingはauthority台帳に残りません。
  dev1はreviewed Sessionのrequest ID・digest・host contextを台帳に記録し、再読時に照合します。
  どちらも人間の本人認証や署名ではありません。
* **新しいmerge対象:** dev0は`github.merge_pr`の5値を固定します。base SHAは含みません。
  dev1はbase SHAを6値目に加え、dispatch前に照合します。
  GitHub PUTにbase SHAの原子的条件はなく、競合は残ります。
* **expiry:** dev0はpreflight後・consume前に再検査しますが、PUT直前には検査しません。
  dev1はbase状態と期限をdispatch直前に再検査します。GitHub受信時刻の原子的保証はありません。

以下の制約表は公開済みdev1を対象とします。
公開済みdev0の機能範囲は上の説明とRelease assetを参照してください。

| 項目 | dev1で実装していること | 実装・認証していないこと |
| --- | --- | --- |
| identity | caller-attested decisionを保持 | 人間の本人確認は行いません |
| decision event | 同じactionへ複数のdecision eventを記録できる。reviewed Sessionはrequest bindingも記録する | 人間の本人認証、supersede、revoke |
| consume | 同じaction IDは同じ台帳履歴内で一度だけconsumeできる | コピー・復元した台帳をまたぐglobal replay防止 |
| action scope | 新規`github.merge_pr`でbase commit SHAを含む6値を固定 | GitHub PUTでのbase SHA原子照合、任意operation |
| expiry | Core TTLとcompanionのdispatch直前の期限を検査 | GitHub受信時刻の原子保証、host側の失効fence |
| portable review | action・expiry・host contextをrequest/responseへcanonicalにbindし、reviewed Sessionでは台帳にも記録 | 実際のeffect境界、lease/revocation、永続resume |
| execution | 別executor向けdata、companionのattempt/Receipt adapter | Core内のexecutor、credential、retry、daemon、callback |
| verification | Receipt/Verificationのshapeとbinding、read-back producer | verifier、人間identity、外部真実、read-only認証 |
| package check | 同梱inventoryとdigestを検査 | host、全インストールコード、外部安全性 |
| public result | PR #18のbounded result | generic safety、production readiness、private trace再現性 |

本実装は、本番運用または規制対象の高リスク用途への適合を認証するものではありません。
一回限りの再利用拒否は、ひとつの信頼されたローカル台帳履歴に限られます。
reviewed Sessionのv1台帳には、元requestのID・digest・host contextを記録して再読時に照合します。
直接Coreのv0判断記録と旧記録は読めますが、どちらも人間本人の認証にはなりません。

## 現在の参照profile（dev1）

最初のcurrent reference profileは `github.merge_pr` です。
これはMothershipの用途全体ではなく、6つの実行パラメータの固定、判断との照合、
台帳記録、一回限りのconsume境界を具体化した最初の実装例です。

現在固定する値:

- repository
- pull request number
- expected head SHA
- expected base branch name
- expected base commit SHA
- merge method

新規実行では最初とPUT直前のGETでbase SHAを照合し、独立readbackではmerge commitの第1親とも照合します。
GitHubのPUTにはbase SHAの原子的な条件がないため、その間の競合は排除できません。
旧5値の保存記録は読取対象のままで、新しい実行権限としては使えません。
`expires_at`はaction digestに含まれませんが、portable review requestの
digestには期限とhost contextが含まれます。request digestは署名ではなく相関値です。
統合側は毎回新しい `action_id` を発行し、表示した発行情報と期限へ応答を対応付け、
遅延または再利用された応答を拒否してください。

## 責務分担

UME-HARNESSは、人間の意図を範囲の見えるローカル作業案へ整理します。
Mothershipは、人間の判断をひとつの外部操作に対する限定Authorityへ結び付けます。

<p align="center">
  <img src="assets/readme/ja/ume-stack-responsibility.svg"
       alt="UME-HARNESS、Mothership Core、補助bridge、8つのadapter/evidence route、read-back Verificationの責務図。"
       width="760">
</p>

薄いHarness候補は依頼整理を担い、ローカル作業の権限・実行にはホスト標準機能を使います。
[明示的なhandoff候補](docs/thin-harness-handoff.md)は、実Git観測、具体的な操作の判断、
既存Session、独立readback、同じ入口への結果表示と保存再読を接続します。
既定は合成入力・模擬通信のローカル経路です。
更新版ソースには[明示的なGitHub実接続](docs/thin-harness-handoff.md#explicit-live-github-entry)もあります。
同じ認証での本人・repo権限確認、端末でのexact request確認、1回の実行と独立readbackを分けます。
v0.4.2以後の追加で、旧固定pinには含まれません。独自Leaseは追加していません。
隔離した#70の実canaryは1経路だけの結果で、人間の使いやすさや通常設定の受入ではありません。
公開wheelだけで各hostへ自動接続されるわけではありません。
旧Lease依存の補助bridgeはlocal lease観測をCore contextへ渡すだけで、過去版の互換経路として残しています。
任意GitHub companionは実行、receipt変換、opt-inのread-back Verification producerを担います。
transportと実際のeffect境界は別途構成し、VerificationはReceiptとは別の記録として扱います。

### UME Stack全体の個人運用で確認した記録

**個人運用で確認した一例では、承認後も保護規則が働き、その経緯を記録で確かめられた。**

UME Stackの個人運用記録では、人間が承認したpushに対しても、保護規則がエージェントの実行を拒否した事例を確認しています。
後続の人間によるpushは別の操作として記録されています。
承認、エージェントの実行拒否、その後の操作を区別して追える、具体的な一例です。

2026年9月14日〜10月13日（JST）の作業用Mac 1台で、CC側gate（実行前の停止チェック）の停止記録を55件確認しました。
CCの会話では、人間が直接承認を伝えた6発話の中に、操作承認トークンが計10回出現しました。発話数と出現回数はいずれも確認できた下限です。停止記録の実運用・試験の内訳は未確定です。

これらはUME Stackでの観測結果です。Mothership単独の効果や安全性を証明する数値ではありません。
確認したminiのMothership台帳では、対象期間内の記録は0行でした。

この集計は、Mothershipを含むUME Stack全体のうち、上記のホストと記録源で確認した範囲です。
原本ログは非公開であり、公開資料だけで集計全体を再現できるものではありません。

## PURPOSE

人間とAIが仕事を分け合うには、「できる」と「やってよい」を分ける必要があります。
Mothershipは、AIを止めることではなく、人間が具体的な仕事を安心して任せられるように、
その受け渡しを曖昧にしないことを目指します。

| 区別 | 意味 |
| --- | --- |
| Capability | AIやツールに何ができるか |
| Authority | そのうち何をしてよいか |
| Decision | 人間が今回どこまで任せると決めたか |
| Execution | 現実にどの操作が行われたか |

安全性は製品カテゴリーではなく、これらを混ぜずに扱うための成立条件です。

## 現在のMothership Core

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/readme/ja/mothership-flow-poster.png">
    <source media="(max-width: 600px)" srcset="assets/readme/ja/mothership-flow-poster.png">
    <img src="assets/readme/ja/mothership-flow.gif"
         alt="操作を固定し、台帳履歴内で一度だけconsume。実行報告と独立確認を分け、記録を別の人やAIへ読取専用で渡す。"
         width="100%">
  </picture>
</p>

これは開発ラインの仕組みの図解です。実行系のreview request、Core、任意companion、
Receipt adapter、別経路の独立確認と、保存結果の読取専用経路を区別しています。
8つのhost/evidence routeすべてが実行・承認を行うわけではありません。
local checksの説明であり、GIFそのものは実行証拠ではありません。
図中のversion表記は公開済みdev0の制作時点です。dev1で追加した台帳v1・base SHA照合・実行直前の期限検査は上記の本文を参照してください。
動きを抑える設定または600px以下の画面では、同じ意味の縦型静止ポスターを表示します。

対応済みの実行パラメータを固定してから、人間の判断として渡された応答を
action IDとdigestへ照合し、判断eventを記録します。同じaction IDのconsumeは、
ひとつの信頼されたローカル台帳履歴内で一度だけです。

### 権限の取り出しと、仕事の完了は別

<p align="center">
  <img src="assets/readme/ja/record-boundaries.svg"
       alt="権限使用、Receipt、独立Verification、保存結果の閲覧を分ける。UNKNOWNと欠落を保持し、閲覧で権限を作らない。" width="840">
</p>

Mothershipは実行報告と独立確認の記録を分けて検証します。
任意adapterはterminal attempt pairをReceiptへ変換し、companionのopt-in read-back producerは別のVerificationを作ります。
UNKNOWNを保持します。
finish欠落は拒否します。ReceiptのSUCCESSだけでは独立確認になりません。

## 詳細ドキュメント

### コードツアー

- [`orchestration/lib/action_authority.py`](orchestration/lib/action_authority.py) — 操作の固定と判断の照合
- [ledger implementation](orchestration/lib/action_authority_ledger.py) — 台帳への追記と一回限りの使用
- [external-action contracts](orchestration/lib/external_action.py) — 結果報告と独立確認の記録形式
- [`tests/test_action_authority.py`](tests/test_action_authority.py) — Authority Coreの境界テスト
- [ledger tests](tests/test_action_authority_ledger.py) — 再利用と台帳履歴のテスト
- [external-action tests](tests/test_external_action_contracts.py) — 外部操作の記録形式のテスト

### 公開済みprerelease: Core 0.5.0.dev0 + companion 0.3.0.dev0 + adapters 0.1.0.dev0

[v0.5.0.dev0のGitHub prerelease](https://github.com/UMEBOSHIISAN/mothership/releases/tag/v0.5.0.dev0)は、
v0.4.2の境界を保持してportable review APIを加えたCore、厳密なバージョンで依存する任意のGitHub companion、
同じ版の任意adaptersを、3 wheel・3 sdistとして配布しています。
tagは `f63f86f76155381ae4e9847d4c49a9efaa4bda9f` です。
この公開版のreaderにはlegacy/v1形式、期待するaction/input digest照合、限定された拒否説明が含まれます。
新規mergeのbase commit SHA固定、review request bindingの台帳記録、PUT直前の期限再検査はdev1の追加です。
mainのHEADと公開tagは別々に確認してください。v0.4.2のwheelやtagは変更されません。

### 公開済みdev1: Core 0.5.0.dev1 + companion 0.3.0.dev1 + adapters 0.1.0.dev1

[v0.5.0.dev1](https://github.com/UMEBOSHIISAN/mothership/releases/tag/v0.5.0.dev1)（2026-12-04公開、tag `v0.5.0.dev1`、Release asset 7点）には、v0.4.2の境界を保持してportable review APIを加えた
Core `0.5.0.dev1`、それに厳密に依存する任意導入のGitHub companion
`0.3.0.dev1`、および同じcheckoutで利用する任意導入のadapters
`0.1.0.dev1`が含まれます。公開配布物とソースの対応は、
[GitHub Releases](https://github.com/UMEBOSHIISAN/mothership/releases)のtagとassetで確認してください。
v0.4.2のwheelやtagは変更されません。

Coreは `github.merge_pr` のexact parameterを検証して `FrozenAction`へ固定し、
caller-attestedな判断を照合して、信頼されたlive ledgerで一度だけconsumeします。
加えて `mothership.action_review` は、live `FrozenAction`、期限、host contextを
共有する純粋なrequest/response検証を提供します。ledger書込み、consume、network、credential、
executor callback、host runtimeのlease/revocation強制は行いません。

GitHub companion（opt-in）は、Core発行の `FrozenAction`、厳密な台帳path、approval event ID、
明示transportだけを受け付けます。read-only preflight後にCoreのconsume結果を使ってattemptを記録し、
最大1回のPUTを試みます。認識済みのclient failureは `failure`、その他のfailure・timeout・矛盾した応答は
`reconciliation_required` として保持されます。finish欠落など不完全なpairはadapterがrejectし、retryや
reconsumeは行いません。companionの `github-execution-attempt.v1` はCoreのReceipt/Verificationとは別です。

opt-inの[receipt adapter](examples/github_receipt_adapter.md)は、検証済みterminal attempt pairを
Coreの `external-action-receipt.v0` へ投影します。callerが渡す `action_id`、`action_sha256`、
`consume_event_id` を正確に照合し、`github-attempt:<start event ID>` と
`canonical_json_sha256({"started": started, "finished": finished})` を証拠参照に使います。
validなterminal pairでは、強いsuccessは `SUCCESS`、認識済みclient failureは `FAILED`、その他のfailureと
`reconciliation_required`は `UNKNOWN` へ投影されます。欠落・曖昧・未観測の値を `SUCCESS` に補完せず、finish欠落や
不整合pairはrejectされます。adapterはauthorityを付与せず、記録を認証・保存せず、独立したverifier recordも生成しません。

Coreとcompanionは別packageで、adapterとread-back producerの利用はopt-inです。自動runtime bridgeや
別repo間の自動接続はありません。portable review APIの使い方は [action review guide](docs/action-review.md)、
責務と接続条件は [composition guide](docs/composition.md)、8つのhost/evidence routeは
[integration catalog](docs/integrations.md) と [host adapter guide](docs/host-adapters.md) に整理しています。
オフラインの合成例は、source checkoutのルートで
`PYTHONPATH=.:packages/mothership-github python examples/github_receipt_adapter.py` を実行してください。
出力は合成recordのbinding確認であり、GitHub操作、credential、ledger consume、独立した外部確認を示しません。

companionのopt-in `verify_merge_pr()` は、Coreが発行した正確な `FrozenAction` と検証済みReceiptへ結び付いた
GitHub read-back Verificationを生成できます。既定経路は公開tokenless GETを最大2回（PRとGit Databaseのmerge commit）だけ行い、
PRとcommitのサニタイズ済みprojection、UTCの取得境界、固定reason code、canonical hashだけを保持します。
不正・矛盾・時刻不整合は `UNKNOWN`、対象head・baseまたはmerge topologyの有効な不一致は `MISMATCH` として残り、
ReceiptのstatusはVerificationを選びません。authority/ledgerのconsumeや書込み、executor呼出し、retry、pollingは行いません。
注入openerの結果はsynthetic/host-attestedなオフライン証拠であり、GitHub・executor・人間・merge方法の認証ではありません。
詳しくは [offline read-back example](examples/github_readback_verification.md) と
[composition guide](docs/composition.md) を参照してください。read-back producerはcompanionに
含まれるopt-in機能ですが、Receiptとは別経路のVerificationを作るもので、人間やGitHubの認証ではありません。

保存済みbundleを読むための別入口として
`verify_recorded_merge_pr(action, receipt, *, opener=None)` も提供します。これは
plainなdetached action mappingと結び付いたReceiptをcaller-attestedな記録として検証し、
同じ観測処理を使います。`FrozenAction`の復元・再発行、Authorityの使用、ledgerやexecutorへの呼出しは
行いません。既存の `verify_merge_pr()` は引き続きliveなCore-issued `FrozenAction`を要求します。
adaptersの `mothership-evidence readback` は、この保存済み入口を明示的に選ぶCLIです。
`export`、`inspect`、`inspect --human`、MCPはofflineのままです。

[候補の変更と制約](docs/option-a-candidate.md)。

### 導入する版と検証範囲

Python 3.12以上と、このリポジトリのソースcheckoutが必要です。
まず[clone手順](docs/installation.md#clone-first-install)で取得し、リポジトリのルートで実行してください。
公開済みv0.4.2は歴史的な公開ベースラインです。現在のmain cloneには、PR #43のportable review APIと
PR #45のreadback / inspect-sidecar機能が含まれます。mainのHEADと公開tagのSHAは別々に確認してください。
Coreとcompanionだけのruntimeを固定して既存のオフライン例を実行する場合は、
[portable review APIの導入手順](docs/action-review.md#install-the-source-candidate)を
参照してください。readback / inspect-sidecarのレビュー済みruntimeを固定して試す場合は、
[host adapter guideの固定setup](docs/host-adapters.md#install-the-source-candidate-in-one-checkout)を
使ってください。固定したruntimeと現在のcheckoutのrevisionを、それぞれ記録してください。


### GitHubのPRを1件扱う入口

source checkoutの[参照consumer](examples/github_merge_reference.md)で、対象の表示、
exact actionへの承認、一度だけの実行まで進められます。`--verify-result`を指定すると、
同じプロセスでReceipt生成と公開GitHubの独立read-backまで行います。
実行成功と確認済みを分けて表示し、不明な結果を自動再実行しません。
実行には対象PRの選択と端末での明示承認、手入力のtokenが必要です。
さらに `--save-result` を指定すると、操作内容・実行報告・独立確認を台帳フォルダの
`result.jsonl` に保存します。tokenは保存せず、既存ファイルは上書きしません。
保存失敗はエラーになり、途中までの記録を完了証拠と扱ったり、操作を自動でやり直したりしません。
初回のPR取得に失敗した場合は、HTTP statusや通信・応答検証の分類を秘密情報なしで表示します。
診断分類と保存範囲は[参照consumerの説明](examples/github_merge_reference.md#diagnose-an-initial-preflight-stop)を確認してください。

### 結果閲覧と明示的なreadback

任意のadaptersを同じcheckoutから導入した場合は、手元にあるevidence bundleを
`mothership-evidence inspect --human`の標準入力へ渡すと、承認の記録、権限使用の記録、
実行報告、独立確認、欠けている証拠を分けて読めます。
ReceiptがSUCCESSでも独立確認の記録がなければ、確認済みとは表示しません。
このreadback producerが生成したVerificationでは、固定reason codeとbounded explanationを含む
`observed_state.summary`をエスケープして表示します。既存またはcaller-suppliedなVerificationの要約は
任意のcaller-reported表示データとして扱い、要約文からtrustedなstructured reasonを推測したり、出所を認証したりしません。
操作の再実行は勧めません。read-backの完全な観測evidenceは、Verificationの
`evidence_refs`にあるcanonical hashと照合できるsidecarとしてcallerが保持します。
保存したsidecarも明示的に渡すと、hash・操作ID/digest・観測状態のbindingを自動照合し、
caller-reportedな理由コード、観測時刻、次の読み取り確認をまとめて表示します。

コマンド: `mothership-evidence inspect --human --readback-evidence readback-evidence.json < verified.json`

この例には、先に保存した `verified.json` と `readback-evidence.json` が必要です。
`inspect`は保存済み記録をオフラインで読み、ネットワーク通信は行いません。
入力はサイズ制限付きの通常ファイルです。不一致や不正な入力は終了コード2で停止し、説明を出しません。
一致は記録同士の整合性であり、出所認証・操作の因果関係・現在の状態の証明ではありません。
記録がないことは、操作や確認が行われなかった証明ではありません。
出所は引き続きcaller-attested / source-unverifiedです。これはローカルな読み取り経路で、
Dotsの実機受入や外部操作の実在を証明するものではありません。
保存済みbundleのread-backは、入力の `missing == ["verification"]` を検証してから、
[ガイドのreadback手順](docs/host-adapters.md#read-only-evidence-routes)で元bundleを残したまま実行します。
exit status `0`を要求し、stderrのsidecarを保持してください。

明示的に呼び出した `mothership-evidence readback` は、最大2回のpublic tokenless GETを行います。
credential、retry、polling、Authority、
executor、ledger write、external effectを使いません。成功時のstderrはerror logではなくsidecar dataです。
stdoutとstderrを分離し、`2>&1`で結合しないでください。exit statusが0以外ならpartial outputを含む
両方のファイルを破棄し、0かつcanonical hash照合に成功した場合だけ結果を保持します。
[導入・合成bundleの例](docs/host-adapters.md#read-only-evidence-routes)。

### 背景と互換性

この境界は、承認時に見た対象と実行時の対象がずれた運用事故、および未確認のtool failureを
success summaryとして扱った事故から学んでいます。labelをevidenceとして扱わず、不明なら停止します。

Frontdoor、WGM、Router、Secretaryのprotocolはlegacy 0.2互換と履歴のために残しています。
現在のAuthority Core実行経路ではありません。

### リファレンス

- [Architecture](docs/architecture.md)
- [Installation](docs/installation.md)
- [Protocols](docs/protocols.md)
- [Security model](docs/security.md)
- [Composition guide](docs/composition.md)
- [Portable action review API](docs/action-review.md)
- [Integration catalog](docs/integrations.md)
- [Host adapter guide](docs/host-adapters.md)
- [0.2互換protocolの履歴](docs/legacy/compatibility-0.2.md)
- [English README](README.en.md)

## HISTORICAL BASELINE: v0.4.2

公開済みv0.4.2（歴史的な公開ベースライン）はdocs-onlyのリリースでした。
公開済みprerelease `v0.5.0.dev0` はAuthority Coreのruntime契約を保ち、portable review APIと文書・画像を追加しました。
公開済みprerelease `v0.5.0.dev1`（2026-12-04）は旧記録の読取互換を保ち、新規live mergeでbase commit SHAを含む6値を要求します。
portable review APIはv0.4.2以後に追加されました。

公開済みv0.4.2（歴史的な公開ベースライン）が提供したのは、ひとつの対応済み外部操作を固定し、
caller-attestedな人間の判断と照合し、ローカル台帳へ記録して一度だけ取り出す境界です。

実装済み:

- 対応済み操作パラメータの検証と `FrozenAction` への固定
- approve / rejectとaction ID・digestの照合
- decision eventのローカル台帳への記録
- 同じ信頼されたローカル台帳履歴での一回限りのconsume
- executorのReceiptと別経路Verificationを分けるclosed contract

v0.4.2当時に含まなかったもの:

- UME-HARNESSとのruntime bridge
- 汎用executor、verifier producer、credential manager、retry、daemon
- human identity authentication
- 任意operationや自動実行

proposalとevidenceは判断材料ですが、FrozenActionへ機械的に結び付けられません。
Mothershipは、対応済みの実行パラメータを別に受け取り、それを先にfreezeします。

**v0.4.2での変更点（歴史的な公開ベースライン）**

README画像の生成用依存関係をPillow 11.3.0から12.3.0へ更新しました。
日英のGIFと静止ポスターを再生成し、`SHA256SUMS`を更新しています。
図の意味、Authority Coreの機能、実行権限の扱いは変わりません。
Pillowは画像生成時だけ必要で、Mothershipの実行時依存関係には追加されません。
オフラインのAuthority Core walkthroughを追加しました。
runtimeのAuthority Core挙動、承認受理条件、対応操作profileはv0.4.1から変更していません。

v0.5.0.dev0の画像生成用pinはPillow 13.0.0です。この更新では既存のGIF・PNGを再生成せず、
commit済みの画像bytesとそのchecksumを保持します。新pinで再生成した画像はbytesと画素が異なるため、
既存画像を再生成するときは更新前のsource revision `57e967a`、Pillow 12.3.0、
同等のbuild環境を使い、
`SHA256SUMS`でbytesの一致を確認してください。

**v0.5.0.dev0開発版での追加**

`build_review_request()` と `validate_review_response()` を使う純粋なportable review seamを追加しました。
responseはhostが保持したoriginal requestとlive `FrozenAction`へ照合され、期限切れやhost contextの変更は
approve / rejectの前に停止します。これは実行時の失効fence、永続resume、host adapter、人間の本人確認を提供しません。

### source checkoutの実行例

Coreのwalkthroughはv0.4.1公開後に追加された例で、v0.4.1タグやwheelには含まれません。
v0.4.2のwheelにも含まれません（source checkout専用の実行例です）。

## 公開結果の一例

[PR #18の公開結果](docs/evidence/github-merge-pr-e2e-20260903/README.md)は、
隔離されたcanary baseに対するひとつの `github.merge_pr` を記録した一例です。
公開GitHubのread-backから、対象head SHA、merge commit、親、対象差分量を確認できます。

<p align="center">
  <img src="assets/readme/ja/pr18-public-result.svg"
       alt="PR #18を隔離用ブランチへ統合した公開結果。PR元コミット、統合後コミット、1ファイル5行、公開本線が対象外であることを示す。"
       width="720">
</p>

これはPR #18に限った公開結果です。非公開の全履歴を公開物だけで再現できること、
汎用的な安全性、本番運用への適合は主張しません。

## License

プロジェクトのコードはMITです。詳細は [LICENSE](LICENSE) を参照してください。
README asset生成用に同梱するNoto Sans JPは
[SIL Open Font License 1.1](assets/readme/source/fonts/OFL-1.1.txt)です。
