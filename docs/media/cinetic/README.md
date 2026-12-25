# Cinetic launch film — AI 短剧生产系统

A 21.5 s launch film for **AI 短剧生产系统** (AI Short Drama Production System): *一套生产内核 · 三种工作台皮肤*. Code-rendered frame by frame (Skia) with an original synthesized score — no screen recording, no stock assets, no third-party audio.

| File | What it is |
|---|---|
| `film.py` | Director + renderer. `--frame N --out x.png`, `--render --out out/cinetic-launch.mp4`, `--poster`, `--contact-sheet`, `--selftest` |
| `art.py` | Art kit: palette, Source Han fonts, easing, text/UI primitives, pet SVG loader, the hero keyframe painter |
| `audio.py` | Deterministic score + sound design synthesizer and BS.1770 loudness meter (`--out`, `--check`) |
| `timeline.py` | Shared clock: 30 fps, 21.5 s, shot boundaries, key beat frames |
| `out/cinetic-launch.mp4` | The film — 1920×1080, 30 fps, 21.5 s, H.264 High yuv420p (bt709) + AAC-LC 48 kHz stereo, faststart, 7.1 MB |
| `out/poster.png` | End-card still (frame 622) |
| `out/contact-sheet.png` | 12-frame contact sheet with timestamps and shot labels |

## Concept

One shot — **EP01 · SC03 · SH07** — travels the whole pipeline without ever losing its identity:

**剧本 → 结构化分镜 → 资产绑定 → 关键帧 / 视频 / 配音 → 审片 → FFmpeg 合成导出 → 一套生产内核 · 三种工作台皮肤 → 定版**

**One visual rule:** the amber **SH07** tag rides the six-stage rail (`01 剧本 → 06 导出 · PIPELINE`) through every shot. Each cut is also a handoff to the next station, and the same keyframe illustration (rainy-night convenience store, 林夏 in a yellow raincoat) is bound, generated, reviewed, rendered and delivered unchanged.

**小剧灵** (the project's real pet SVGs in `assets/pet/`) appears in three forms plus the closing mark: wave (S1 opening), run (S2 asset docking / rail zip), celebrate (S6 skins payoff and S7 end mark).

## Timeline

| Shot | Seconds | Frames | Headline | Beats |
|---|---|---|---|---|
| S1 | 0.0–3.0 | 0–90 | 把剧本，拆成镜头 | Opens in action: script lines arrive (`雨下得很大。` … `“还有热咖啡吗？”`), a scan sweeps, the text morphs into a structured storyboard row table (景别 / 镜头描述 / 台词 / 时长 4.0 s / 角色 林夏). Pet waves. |
| S2 | 3.0–6.0 | 90–180 | 绑定资产，锁定一致 | Four asset cards dock into the SH07 frame — 角色 林夏 `asset_char_linxia v3`, 场景 便利店门口 `asset_scene_store v2`, 服装 黄雨衣 `asset_costume_coat v1`, 道具 风铃 `asset_prop_chime v1`. Caption: `asset + asset_version → 绑定到 SH07` / 绑定即锁定参考，后续生成不可漂移. Pet runs in. |
| S3 | 6.0–10.0 | 180–300 | 关键帧、视频、配音 | `generation_task` list runs 关键帧 → 视频 (两段式 submit → poll) → 配音 → 字幕; `model_route` panel shows 候选 1 `provider-a / model-x` timing out (`504`, transient, `attempt #1`) → `fallback` → 候选 2 `provider-b / model-y` `200 OK` (`attempt #2`), footer `fallback ≤ 2 · 尝试必落 generation_attempt`. Notes: `credit_hold` 预扣, 审核门禁 输入/输出双向. Six blips stand in for the voice line. |
| S4 | 10.0–13.0 | 300–390 | 规则先校验，人来按下通过 | `review_queue`: SH05 / SH06 通过, SH07 审选中, SH08 排队中. 连续性校验 ticks five rules (角色一致 · 林夏, 服装连续 · 黄雨衣, 轴线/站位, 内容审核 · 输入/输出, AI 标识 · 显式水印 + 隐式元数据). The cursor presses 通过 at 11.5 s; stamp lands `SH07 已通过`, card returns to the rail. |
| S5 | 13.0–15.5 | 390–465 | 分阶段合成，直出成片 | `render_job` (FFmpeg): 01 拼接 concat 9:16, 02 字幕 SRT, 03 响度归一 `loudnorm −14 LUFS`, 04 AI 标识 显式水印 + 隐式元数据, 05 输出成片 MP4 · H.264 · AAC 48 kHz. Deliverable card: `EP01_SC03_SH07_v2.mp4`, 状态机 done. |
| S6 | 15.5–18.5 | 465–555 | 一套生产内核 → 三种工作台皮肤 | The shared kernel slab splits into 快速创作 `personal · P1`, 工作室生产 `team · P0 / MVP`, 企业项目 `enterprise · P2` (templates + one-tap, storyboard/budget, multi-level approval + `audit_log`). Base strip: 共用底座 默认开启 · 不可关闭 — 内容审核 / AI 标识 / 租户隔离 / 预扣计费. Pet celebrates. |
| S7 | 18.5–21.5 | 555–645 | AI 短剧生产系统 (end card) | Pet closing mark, title, `AI Short Drama Production System`, links, `艾瑞可 erik · erik.xyz`, `Apache-2.0`, `v1.0`. Settled by 19.6 s, **fully still from 20.0 s to 21.5 s (1.5 s hold)**. |

Every shot cuts on motion: the next shot's headline and first element are already arriving on the cut frame; the outgoing shot exits on the rail.

## Sound

100% original, synthesized in `audio.py` from numpy/scipy math — no samples or recordings.

- 120 BPM, F major pad / bass / pluck bed; 11 chords aligned to shot boundaries; kick, clap, hats, toms, crash; foley synced to picture beats (scan sweep, row ticks, dock pops, timeout buzz, fallback boing, press sub-drop, render riser, skins split, confetti, lock bells); synthetic stereo convolution reverb; 8 ms fade-in, 0.8 s fade-out.
- Mastered to **−15.0 LUFS integrated** (ITU-R BS.1770-4 K-weighted gated) with true peak **−2.4 dBFS** (4× oversampled), LRA 1.7 LU.
- Deterministic: same source → byte-identical WAV (fixed RNG seeds, 16-bit TPDF dither).

## Rebuild

Requirements: Python 3.12 with `skia-python`, `numpy`, `scipy` (build used `/tmp/cinetic-venv`); `ffmpeg` on `PATH`; Source Han fonts (see below). Run from this directory.

```bash
PY=/tmp/cinetic-venv/bin/python
$PY film.py --selftest                                # invariants: shots, hold stillness, determinism, motion blur
$PY audio.py --check                                  # meter self-tests + full build assertions
$PY audio.py --out /tmp/score.wav                     # standalone score WAV (not shipped)
$PY film.py --frame 345 --out /tmp/still.png          # any single frame
$PY film.py --render --out out/cinetic-launch.mp4     # full film (~2 min on 8 cores; audio is built into a temp dir)
$PY film.py --poster                                  # -> out/poster.png (frame 622)
$PY film.py --contact-sheet                           # -> out/contact-sheet.png
```

`--render` accepts `--start N --stop M --workers K --crf 17 --preset slow`. The temporary WAV and raw frames stay in `/tmp`; only the deliverables above belong in the repo.

## Verification

Measured on the shipped `out/cinetic-launch.mp4`:

| Check | Command | Result |
|---|---|---|
| Streams | `ffprobe -v error -show_entries stream=codec_name,profile,width,height,pix_fmt,color_range,color_space,r_frame_rate,nb_frames,duration,sample_rate,channels,channel_layout -of default=nw=1 out/cinetic-launch.mp4` | video `h264` High, 1920×1080, `yuv420p`, `tv` / `bt709`, 30/1 fps, 645 frames, 21.500 s; audio `aac` LC, 48000 Hz, 2 ch stereo, 21.500 s |
| Container | `ffprobe -v error -show_entries format=format_name,duration,size,bit_rate:format_tags=title -of default=nw=1 out/cinetic-launch.mp4` | MP4 (isom), 21.500 s, 7,091,258 bytes (7.09 MB), 2.64 Mb/s, lavf encoder; title `AI 短剧生产系统 · Cinetic launch film` |
| Faststart | scan top-level atoms: `moov` @ 32 < `mdat` @ 23416 | moov before mdat |
| Loudness | `ffmpeg -hide_banner -nostats -i out/cinetic-launch.mp4 -af ebur128=peak=true -f null -` | Integrated **−15.0 LUFS**, LRA 1.7 LU (low −15.5 / high −13.9), True peak **−2.4 dBFS** (≤ −1 dBTP) |
| Determinism | build `audio.py` twice, `cmp` | byte-identical WAV; `film.py --selftest` frame render is bit-identical across calls |
| End hold | `film.py --selftest` + decoded-frame diff | source frames 600–644 identical; an I-frame is forced at 20.0 s, decoded frames settle within 5 frames, then differ by ≤ ±2 levels (0 px > 2) from frame 608 to the end — still for the rest of the 1.5 s hold |

Muted legibility and decode quality were checked by inspecting `out/poster.png`, `out/contact-sheet.png` and frames extracted from the decoded MP4 (0.0, 2.0, 5.4, 8.0, 11.5, 14.8, 17.4, 18.7, 20.0, 21.4 s), plus the 12 contact-sheet frames.

## Tool versions

- Python 3.12.13; skia-python 144.1; numpy 2.5.5; scipy 1.18.1 (uharfbuzz 0.57.0 also present in the build venv)
- ffmpeg / ffprobe 6.1.5-0deepin12 (libx264 High 4.1, AAC-LC 256 kb/s, `-movflags +faststart`)
- Fonts (SIL OFL 1.1, Source Han / Noto CJK family):
  - `/usr/share/fonts/opentype/source-han-cjk/SourceHanSansSC-Regular.otf`, `SourceHanSansSC-Medium.otf`
  - `/usr/share/fonts/opentype/source-han-cjk/SourceHanMono.ttc` (faces 34 / 44 / 54 for code + API details)
  - `~/.local/share/fonts/思源黑体 CN/SourceHanSansCN-Bold.otf` (display weight)
  - `art.py` falls back to Noto CJK / Noto Sans Mono if the Source Han paths are missing

## Credits & licenses

- **Direction, motion design, code, sound**: original work for this project (erik / 艾瑞可, erik.xyz).
- **Method — Cinetic Studio "Cinetic v3"** by Leonxlnx, MIT license (`LICENSE`: Copyright (c) 2026 Leonxlnx), <https://github.com/Leonxlnx/cinetic>, commit `3f7836b6b7b49f09c4b9768d8930b1ca8004164b` (2026-12-19). The local bundle used here was verified byte-identical to that commit (`sha256` of `SKILL.md` and `scripts/stage.py`). Easing helpers in `art.py` (`part`, `ease_out`, `ease_io`, `back_out`, `arc`) are adapted from Cinetic's `scripts/stage.py` / `spring.py` (MIT).
- **Why not the Cinetic Remotion kit**: the Remotion starter kit was intentionally not used. Remotion's license is source-available but not OSI open source (free for individuals/small teams, paid company license for larger organizations), which is incompatible with shipping this repo's source under Apache-2.0. The film is therefore rendered with plain Python + Skia, keeping all source MIT/Apache-compatible.
- **Pet**: 小剧灵 drawn from the project's own SVGs `assets/pet/pet-{wave,run,celebrate,idle}.svg` (not redrawn).
- **Fonts**: Source Han Sans / Source Han Mono (Adobe / Google, SIL OFL 1.1).
- **Audio**: 100% original, synthesized in `audio.py`.

## Claims & sources

All product facts on screen follow the repository at v1.0.12:

- `README.md` — 六段流水线, Shot 聚合根, `asset + asset_version`, 模型网关 `provider → provider_model → model_route → model_price` with transient fallback, `generation_attempt` / `generation_task`, `credit_hold`, default-on security & compliance (RLS, 双向审核门禁, AI 显式水印 + 隐式元数据), three modes sharing one kernel, FFmpeg staged render (9:16 default, SRT, `loudnorm −14 LUFS`, watermark + metadata), `/api/v1`.
- `docs/mode-config.md` — `personal` 快速创作 (P1), `team` 工作室生产 (P0 / MVP), `enterprise` 企业项目 (P2); plan features + tenant settings; 共用底座 (审核 / AI 标识 / 租户隔离 / 预扣计费).
- `docs/model-gateway.md`, `docs/schema.sql` — route selection, transient-only fallback **≤ 2**, attempt logging, credit hold.
- The "v1.0" pill on the end card is the film's version label; the README's current release is v1.0.12.

The on-screen example is illustrative fiction built from the docs' concepts: 林夏, 便利店, SH05–SH08, 星光便利店, `provider-a` / `provider-b`, `model-x` / `model-y`, the 10:42 / 10:44 audit timestamps and the review quote are placeholder names and times, not real vendors, customers or production data.

## Notes & limitations

- Motion-graphics illustration of the documented flow, not a screen recording of the running app. Steps are compressed for time: LLM storyboard structuring appears instant (the real flow is asynchronous with human confirmation), the voice line is stylized blips rather than TTS, and the model gateway fallback is shown as one timeout → fallback beat.
- The score was verified numerically (LUFS / true peak / LRA, per-shot RMS and band balance, stereo correlation, momentary contour, determinism, meters cross-checked against `ffmpeg ebur128`), not auditioned by ear; it is designed to sit safely under the −16…−14 LUFS / −1 dBTP target with a −2.4 dBFS true peak.
- `film.py` expects the two Source Han font files at the system paths above; elsewhere, edit `_FONT_DIR` in `art.py` (Noto fallbacks cover CJK and mono, Latin display weight may change).
- `art.py` reads `assets/pet/pet-*.svg` relative to the repo root, so the `docs/media/cinetic/` directory depth is assumed.
- `out/poster.png` is rendered at 1 sample (still frame); the film itself uses 2-sample temporal supersampling for motion blur.
- Rebuild timings: ~116 s for the full film (645 frames + audio) on this 8-core machine; `--preset slow -crf 17` yields 7.09 MB.
