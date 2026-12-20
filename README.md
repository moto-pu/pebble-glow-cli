# pebble-glow-cli

Creative Pebble X（USB `041E:3299`）/ Pebble X Plus（`041E:329A`）の照明を、USB HID 経由でコマンドラインから操作するツールです。

> **Creative Technology 社とは関係のない非公式ツールです。** Creative、Pebble X は同社の商標です。利用は自己責任でお願いします。
>
> **状態: 最初の版。** Windows 11 + Pebble X（`041E:3299`）の実機で動作を確認済みです（2026-12-20）。Pebble X Plus では試していません。

## 前提

- **USB 接続が必要です。** 参考資料によると、Bluetooth では照明を操作できません。
- **Windows のネイティブ Python で動かしてください。** WSL2 からは USB HID デバイスが直接見えません（usbipd-win で WSL に渡すとスピーカーの音声も Windows から外れるため、おすすめしません）。WSL から使いたい場合は Windows 側にインストールした `pebble.exe` を呼んでください。
- Python 3.10 以上。依存は [`hidapi`](https://pypi.org/project/hidapi/)（cython-hidapi、Windows 用 wheel あり）だけです。

## インストール（Windows / PowerShell）

```powershell
# uv がある場合
uv tool install git+https://github.com/moto-pu/pebble-glow-cli.git
# または clone して
uv tool install .
# pip の場合
pip install .
```

## 使い方

```text
pebble list                      # スピーカーの HID インターフェース一覧（* が照明用）
pebble on | off                  # 照明 ON / OFF
pebble color red                 # 単色（Static エフェクト）
pebble color "#ff8000"
pebble color red blue            # 2〜5 色を指定すると上→下のグラデーション
pebble color red orange yellow green blue
pebble audio                     # 音声連動（Peak Meter エフェクト）
pebble effect wave --speed 1000  # エフェクトを名前か16進IDで指定して有効化（速度 250〜6000 ms）
pebble speed 500                 # スロットの速度だけ変更
pebble brightness 40             # 明るさ（0〜100 %）
pebble direction bottom-to-top   # 方向（left-to-right / right-to-left / top-to-bottom / bottom-to-top）
pebble color2 blue               # 第2色（Morph で使う）
pebble effect morph --color red --color2 blue   # エフェクトと一緒に色・第2色も指定
pebble slot 1                    # スロット 1〜6 を有効化（Creative アプリで設定したスロットに戻すなど）
pebble effects                   # 対応エフェクト一覧を問い合わせ（応答を16進で表示）
pebble describe 0B               # エフェクトのパラメータを問い合わせ（応答を16進で表示）
pebble raw 25 01 --read          # 任意コマンド送信（調査用）
pebble -n color red              # 送信せずにパケットを表示（dry run）
```

色は `#RRGGBB`、`#RGB`、色名（black/off, white, red, green, blue, yellow, cyan, magenta, orange, purple, pink）で指定できます。

### スロットについて

`color` / `effect` / `speed` は既定で **スロット 6** を書き換えます（参考資料の SignalRGB プラグインと同じ）。Creative アプリでスロット 6 に設定した内容は上書きされます。`-s/--slot` で変更できます。

### エフェクト

スピーカーは `21` の問い合わせに `0B 08 0A 09 04 01 03 07` の 8 種類を返します（実機で確認）。名前は Creative App で使われている名称に合わせています。

| ID | 名前（`pebble effect` で指定可） | 備考 |
|---|---|---|
| `01` | colour-cycle | |
| `03` | static | `pebble color` が使う |
| `04` | wave | |
| `07` | morph | |
| `08` | aurora | |
| `09` | glowing | |
| `0A` | peak-meter | 音声連動。`pebble audio` が使う |
| `0B` | chasers | |

名前と ID の対応は、`03` が Static であること、`22 <ID>` の応答で `0A` だけが速度パラメータを持たないこと（音声で動くエフェクトと整合）、実機での見た目から判断しています。

## PC の電源に合わせて自動で消灯・点灯（Windows）

`scripts/windows/install-power-tasks.ps1` がタスクスケジューラに次の 2 つのタスク（`\PebbleCli\`）を登録します。管理者権限は不要です。

| タスク | きっかけ | 実行 |
|---|---|---|
| Lighting off | シャットダウン・再起動の開始（System / User32 1074）、スリープ・休止（Kernel-Power 42） | `pebble off` |
| Lighting on | ログオン（15 秒後）、スリープからの復帰（Power-Troubleshooter 1、5 秒後） | `pebble on` |

`pebble on` は点灯コマンドだけを送ります。エフェクトやスロットはスピーカー側に残っているので、消す前の状態で点きます。`-NoSleep` を付けるとスリープ関連を外します。削除は `uninstall-power-tasks.ps1` です。

```powershell
uv tool install .            # pebble.exe を PATH に入れる
powershell -ExecutionPolicy Bypass -File scripts\windows\install-power-tasks.ps1
```

**注意:** シャットダウン開始のイベントでタスクを起動するため、Windows の終了処理が先に進むと消灯が間に合わない可能性があります。作者の環境では実機で動作を確認済みです。

## プロトコル

[nenakhov/signalrgb-creative-pebble-x](https://github.com/nenakhov/signalrgb-creative-pebble-x)（MIT）の README「Protocol」節に基づきます。同 README によれば、Creative App の USB キャプチャから解析されたものです。

- HID interface 0、usage page `0xFF01` のコレクションへ、report ID 3 の 64 バイト output report を送る
- 形式: `03 6A 3A <len> 00 <cmd> <args...>`（0 埋めで 64 バイト、`len` = 1 + 引数バイト数）

| コマンド | 意味 |
|---|---|
| `25 01` / `25 00` | 照明 ON / OFF |
| `29 <slot> <effect>` | スロット 1〜6 にエフェクトを設定 |
| `2D <slot>` | スロットを有効化 |
| `2B <slot> 01 01 <FF B G R> ×5` | スロットの 5 色（上から）を設定 |
| `2B <slot> 03 <ms lo> <ms hi>` | スロットの速度（250〜6000 ms） |
| `2B <slot> 01 01 <FF B G R>` | 1色だけの形式。Morph の1色目はこちらでないと効かなかった（実機で確認）。他のエフェクトは未確認 |
| `2B <slot> 02 01 <FF B G R>` | 第2色（※） |
| `2B <slot> 04 <dir> <flag>` | 方向 1〜4（※）。`flag` は App が通常 00 を送る（01 の意味は不明） |
| `27 <0-255>` | 明るさ（※）。全スロット共通 |
| `21` | 対応エフェクト一覧 |
| `22 <effect>` | エフェクトのパラメータ |

※ は Creative App で設定を変えたときのスピーカーとの USB 通信を観察して確認したもの。方向は 4 = bottom-to-top を実機で確認済みで、ほかの 3 つの名前は Creative App の方向の名称に合わせたものです（見た目は未確認）。

## 開発

```bash
uv run --group dev pytest
```

テストはパケット生成と CLI の組み立てだけを確認します（デバイスはモック）。

## 謝辞

プロトコルの基本部分は [nenakhov/signalrgb-creative-pebble-x](https://github.com/nenakhov/signalrgb-creative-pebble-x)（MIT License）の解析結果に基づいています。

## ライセンス

[MIT](LICENSE)
