# ADR-0006 Cinetic motion-design 接入

- 状态：已接受（2026-12-26）
- 关联：`docs/architecture.md` §11、`docs/media/cinetic/README.md`、`docs/plan.md` §4 item 77

## 背景

[Leonxlnx/cinetic](https://github.com/Leonxlnx/cinetic) 是一个面向 coding agent 的 motion-design 技能包（v3，MIT）：由 agent 读 brief、写 Python/Skia 或 Remotion 代码渲染 MP4 + 可编辑源码，附带 kinetic typography、合成特效、节拍/响度/导出检查工具。它不是视频生成模型，不能替代 keyframe/video 模型生成人物剧情镜头；适合片头/片尾/章节卡/对白动效/预告/宣传片。

许可注意：Cinetic 技能本身 MIT；其可选 Remotion kit 依赖 Remotion（Remotion 许可：个人或 ≤3 人营利组织免费，更大营利组织需商业授权）；sound catalog 内录音各自有许可。

## 决策

1. **先采用方案 A（已交付）**：在 `dev` 分支使用 Cinetic Studio 技能 externally 产出一支 21.5 s 项目发布片（1920×1080 · 30 fps · 原创合成配乐），仅在外部工具链用 Python/Skia + FFmpeg 渲染，不使用 Remotion kit、不使用第三方录音；产物与可编辑源码存 `docs/media/cinetic/`（MP4、poster、contact sheet、README/分镜/重建说明），并在 dev 分支 README 与静态官网首页展示。
2. **Phase 2 演进（方案 B）**：产品内模板化 motion 渲染器 —— 独立 `worker-motion` 沙箱镜像（skia-python/opencv/uharfbuzz/ffmpeg + 中文字体白名单），模板化片头/片尾/章节卡/对白金句；作为 `generation_task` 的一类任务（purpose: `title_card`/`chapter_card`/`end_card`/`recap`）接入模型网关路由、审核门禁、AI 标识、版本、预扣计费与渲染合成；纯 Python/Skia 路径规避 Remotion 许可。
3. **Phase 3 演进（方案 C）**：Agent Studio —— 沙箱化 coding agent（Claude Agent SDK / Codex CLI）加载 Cinetic Studio skill，按 brief 生成整支片并返回 MP4 + 源码包。必须：无网络、无密钥、非 root、只读技能目录、CPU/内存/时长/磁盘硬限额、输出 ffprobe 校验、人工审片兜底；仅对高价值定制（宣传片/包装）开放；Remotion 与音乐许可需法务确认后商业化。

## 后果

- 当前不改后端/数据库/前端工作台；发布片用于 README、官网与发布说明。
- 方案 B 需要新增 worker 镜像与依赖体积评估（skia/opencv/uharfbuzz），并扩展任务 kind/purpose、模板版本与测试（帧/ffprobe 断言、沙箱资源上限）。
- 方案 C 的 RCE/非确定性/成本风险高，不进入 MVP。

## 已交付产物

- `docs/media/cinetic/{film.py,art.py,audio.py,timeline.py,README.md}`（可重建源码，Skia + numpy/scipy + FFmpeg）
- `docs/media/cinetic/out/{cinetic-launch.mp4,poster.png,contact-sheet.png}`（21.5 s · 1920×1080 · 30 fps · H.264/AAC · faststart · 原创配乐约 −15 LUFS）
- 官网首页「发布影片」区块（dev 分支 `site/`，媒体文件 `site/assets/media/`）
