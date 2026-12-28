# 縦型ショート動画ツール

`scene.json` に場面を書くと、Blender(bpy)を画面なしで動かして 1080x1920 / 30fps の mp4 を作る。
BGMと字幕も付けられる。

## 準備

Python 3.13 と ffmpeg が必要。

```sh
cd video
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

GPUのないLinuxでは、EEVEEのためにソフトウェア描画も入れる。

```sh
apt-get install -y libegl1 libegl-mesa0 libgl1-mesa-dri
```

## 使い方

```sh
.venv/bin/python make_video.py stills   # 1. 各カットの最初・中央・最後を低解像度で確認
.venv/bin/python make_video.py draft    # 2. 低解像度・コマ数1/3の下書き動画で流れを確認(任意)
.venv/bin/python make_video.py video    # 3. 本描画
.venv/bin/python make_video.py blend    # Blenderで開けるファイルを書き出す(任意)
```

- 結果は `out/<name>/` に出る。`stills.png` は1行が1カットの一覧、`<name>.mp4` が完成品。
- 別の場面を使うときは `--scene scene02.json` のように指定する(`scene02.json` は12カット・60秒の例)。
- 本描画は途中で止めても、もう一度実行すれば続きから描く。絵に関わる指定、顔画像、コードを変えたときは最初から描き直す。
- 字幕とBGMだけを変えたときは描き直さず、仕上げだけをやり直す(60秒の動画で約1分半)。
- GPUのない4コアの環境での目安: 静止画の確認は12カットで約30秒、本描画はカメラ固定のカットで動きのあるコマが約2秒、止まっているコマが約0.3秒。カメラが `to` で動くカットは毎コマ全画面を描くので約4秒。

### 速く描くには

- 寄り・引きは `camera.to` ではなく `camera.zoom` を使う。カメラが止まっていれば、動いた人物と影の周りだけを描く。
- 人物が何もしていない時間は、前のコマを使い回すのでほぼ無料。
- `samples` は 4(縦横2倍で描いて縮小)で十分。9 にすると影のふちが少しなめらかになるが、約2倍かかる。

## scene.json

位置はメートル。`+X` が右、`+Y` が奥、`Z` が上。向きは度で、`0`=右、`90`=奥、`180`=左、`270`=手前。
書き間違いは、描画の前に場所と理由を表示して止まる。

| 項目 | 内容 |
|---|---|
| `output` | 解像度、fps、`samples`(増やすとなめらかだが遅い) |
| `preview` | 確認用静止画の縮小率 `scale` と `samples` |
| `location` | `type` は `meadow`。`seed` で草と雲の配置が変わる。`house` は省略可 |
| `bgm` | 省略可。音声 `file`、頭を飛ばす秒数 `skip`、`volume`、終わりの `fade_out` 秒 |
| `subtitle_style` | 省略可。字幕の大きさ `size`(画面の幅に対する割合)と縦の位置 `y`(0=上、1=下) |
| `characters` | 名前ごとの身長 `height`(0.5〜4)、初期位置、向き、色、表情画像 `faces` |
| `cuts` | 上から順につながる。`duration` は秒 |

### actions(時間はそのカットの頭からの秒)

人物の位置、表情、姿勢、身長は次のカットへ引き継がれる。

| type | 項目 | 動き |
|---|---|---|
| `walk` | `start` `end` `to:[x,y]`(`step` 歩幅は任意) | 歩いていき、足をそろえて止まる |
| `turn` | `start` `end` `to_deg` | 向きを変える |
| `expression` | `start` `to` | 顔を `faces` の画像に切り替える |
| `pose` | `start` `end` `to` | 姿勢を `neutral` `sad` `happy` `cheer`(両手上げ) `wave` `wave_low` `look_up` `look_down` に変える |
| `jump` | `start` `end`(`count` 回数は任意) | その場で跳ねる |
| `height` | `start` `end` `to` | 身長を変える |
| `place` | `start` `to:[x,y]`(`facing_deg` は任意) | 瞬時に移動する |

例: 途中で背を伸ばす

```json
{ "type": "height", "character": "hero", "start": 0.5, "end": 1.5, "to": 2.0 }
```

### subtitles

カットごとに書く。時間はそのカットの頭からの秒。改行は `\n`。

```json
"subtitles": [{ "start": 0.6, "end": 3, "text": "いい天気!" }]
```

### camera

`position`、`look_at`、`lens` を書き、動かすときは `to` に終わりの値を書く。
`zoom` は、止まったカメラの絵を2Dで拡大して寄り・引きに見せる。`center` は動かない点(左上が `[0,0]`、右下が `[1,1]`)。拡大は1.3倍くらいまでがきれい。

```json
"zoom": { "from": 1, "to": 1.2, "center": [0.5, 0.6] }
```

位置は `[x,y,z]` のほか、`{ "character": "hero", "offset": [x,y,z] }` で人物の足元からの距離にもできる(人物を追う)。

### 顔の差し替え

`assets/faces/` の透過PNG(正方形)を差し替えるか、`faces` に名前と画像を足す。画像は頭の正面いっぱいに貼られ、上の約3割は前髪に隠れる。
標準の4枚は `assets/make_faces.py` で作っている。

## コードの分担

| ファイル | 役割 |
|---|---|
| `shortmaker/config.py` | scene.json の読み込みと検査 |
| `shortmaker/character.py` | 6パーツの人形、身長と寸法、キーフレーム |
| `shortmaker/motion.py` | 時刻から位置・姿勢を計算(bpy不使用) |
| `shortmaker/location.py` | 地面、家、空、光 |
| `shortmaker/camera.py` | カットごとのカメラ |
| `shortmaker/materials.py` | 色と顔テクスチャ |
| `shortmaker/render.py` | EEVEE設定、描画 |
| `shortmaker/finish.py` | 字幕とBGMを付けてmp4にする |

テスト: `python3 -m unittest discover -s tests`(bpy不要)

## 素材

- 字幕のフォント: M PLUS Rounded 1c ExtraBold(SIL Open Font License、`assets/fonts/OFL.txt`)
- `assets/audio/scene02_bgm.m4a`: がねしゃ作曲ツールで作ったオリジナル曲「大きくなりたい(1分動画BGM)」
