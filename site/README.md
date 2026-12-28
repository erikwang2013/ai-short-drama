# AI 短剧生产系统 · 静态站点（site/）

本项目官网与文档站：**纯静态、无构建步骤**，直接部署即可访问。
目标地址：`https://package.erik.xyz/ai-short-drama/`（子路径托管），中文在站点根，英文在 `en/`。

- 所有内部链接与资源引用均为**相对路径**（`assets/...`、`about.html`、`../index.html`、`en/index.html`），因此可整体挂载在任意子路径下。
- 无外部字体、无外链图片；外部链接仅限作者主页（`https://erik.xyz`）、GitHub 仓库（`https://github.com/erikwang2013/ai-short-drama`）、仓库 LICENSE 文件（`https://github.com/erikwang2013/ai-short-drama/blob/main/LICENSE`）与发布影片源码目录（`https://github.com/erikwang2013/ai-short-drama/tree/dev/docs/media/cinetic`，均带 `target="_blank" rel="noopener"`，见导航栏、页脚、安装文档、404 页、首页发布影片、项目介绍、使用说明 FAQ 与搜索索引）；唯一的第三方脚本是页脚的 busuanzi 统计（`https://busuanzi.ibruce.info/...`，已加入 CSP `script-src` / `img-src` / `connect-src` 白名单）。
- Three.js 已本地化到 `assets/vendor/three.min.js`（r128，MIT），首页首屏背景动画在无 WebGL / 未加载 THREE / 用户偏好减少动效时自动降级为静态背景。

## 目录结构

```
site/
├── index.html  about.html  changelog.html  install.html  usage.html   # 中文页面
├── 404.html                                   # 中文 404（由 nginx error_page 指向，自带 <base> 解析）
├── en/                                        # 英文页面（与中文一一对应）
│   ├── index.html  about.html  changelog.html  install.html  usage.html
│   └── 404.html                               # 英文 404
├── favicon.svg
├── robots.txt                                 # 含 Sitemap 绝对地址
├── sitemap.xml                                # 10 个 URL（zh + en），含 xhtml:link 语言替代
├── README.md                                  # 本文件：部署与维护说明
├── README.project.md                          # 项目仓库 README.md 的副本（站内“参考 README”）
├── tools/check_site.py                        # 静态站点自检脚本（仅依赖 Python 3 标准库）
├── tools/check_ui.py                          # 浏览器交互 / 无障碍冒烟测试（可选，需 Playwright）
├── tools/axe.min.js                           # vendored axe-core 4.10.2（MPL-2.0，WCAG A/AA 审计）
└── assets/
    ├── css/main.css                           # 全部样式（设计变量、响应式、深色电影感主题）
    ├── js/main.js                             # i18n、搜索、灯箱缩放、弹窗与焦点管理、返回顶部等
    ├── js/hero3d.js                           # 首页 Three.js 背景（粒子星座 + 线框片格）
    ├── js/search-data.js                      # 站内搜索索引 window.SITE_SEARCH = { zh: [...], en: [...] }
    ├── vendor/three.min.js                    # Three.js r128（本地 vendor）
    ├── media/
    │   ├── cinetic-launch.mp4                 # 发布影片（21.5 s，1920×1080，30 fps，H.264/AAC，~7.1 MB，faststart）
    │   └── cinetic-poster.png                 # 发布影片封面（1920×1080 结尾定版帧，~227 KB）
    └── img/
        ├── og-zh.png  og-en.png               # Open Graph / Twitter 卡片图 1200×630（源文件 og-zh.svg / og-en.svg）
        ├── pet/pet-*.svg                      # 小剧灵形象（7 个姿态）
        ├── zh/                                # 中文图表与赞赏码（pipeline / architecture / modes / consistency / model-gateway / security / donate-*）
        └── en/                                # 英文图表与赞赏码（与 zh/ 独立）
```

## 本地预览

```bash
cd site
python3 -m http.server 8765
# 中文：http://localhost:8765/
# 英文：http://localhost:8765/en/
```

直接双击 `index.html`（`file://`）也能浏览：除 404 页依赖 `<base>` 脚本外，其余页面与搜索均为相对路径，可离线工作。

运行自检（页面存在性、链接/资源解析、图片 alt/本地化、语言切换、busuanzi、搜索索引锚点、sitemap 等）：

```bash
python3 site/tools/check_site.py
# 带本地 HTTP 验证（可选）：
python3 site/tools/check_site.py --http
# 浏览器交互 / 无障碍冒烟（可选，需要 Python Playwright 与 Chromium；使用 vendored axe-core 4.10.2（MPL-2.0，见 site/tools/axe.min.js 文件头）做 WCAG A/AA 审计）
PLAYWRIGHT_CHROMIUM_EXECUTABLE=/path/to/chrome python3 site/tools/check_ui.py
# CI / 发布前使用严格模式：缺少 Playwright 或 Chromium 时返回非零，不再静默跳过
python3 site/tools/check_ui.py --require-browser
```

## 部署到子路径 `/ai-short-drama/`

需要：**静态文件服务**即可；未知路径必须返回 404（不要配置成 SPA 回退到 `index.html`），并把 `error_page 404` 指向 `/ai-short-drama/404.html`。

nginx 参考配置（按实际证书与目录调整）：

```nginx
server {
    listen 443 ssl http2;
    server_name package.erik.xyz;

    # ssl_certificate     /etc/ssl/.../fullchain.pem;
    # ssl_certificate_key /etc/ssl/.../privkey.pem;

    gzip on;
    gzip_comp_level 5;
    gzip_min_length 1024;
    gzip_types text/css application/javascript image/svg+xml application/xml application/json text/plain;

    server_tokens off;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "DENY" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Permissions-Policy "camera=(), microphone=(), geolocation=(), payment=()" always;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    # 内联 404 <base> 脚本的 sha256 见 deploy/site/nginx.conf；脚本改动时需同步更新该值
    add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'sha256-c8r04ZXFkzh454vPT69xBFBwit5m60ti4YErcE/d/Hs=' 'sha256-L2VEVy+3r3IT9lThRNz5oN4J6q8moqpjchkwW3kJfrM=' https://busuanzi.ibruce.info; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://busuanzi.ibruce.info; media-src 'self'; font-src 'self'; connect-src 'self' https://busuanzi.ibruce.info; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'" always;

    # 可选：brotli on; brotli_types text/css application/javascript image/svg+xml application/xml;

    location = /ai-short-drama {
        return 301 /ai-short-drama/;
    }

    # 带指纹/内容稳定的静态资源可长缓存（expires 自带 Cache-Control；不要在 location 内再 add_header，避免屏蔽上面的安全头）
    location ^~ /ai-short-drama/assets/ {
        alias /var/www/ai-short-drama/site/assets/;
        access_log off;
        expires 7d;
        try_files $uri =404;
    }

    location ^~ /ai-short-drama/ {
        alias /var/www/ai-short-drama/site/;
        index index.html;
        try_files $uri $uri/ =404;
        error_page 404 /ai-short-drama/404.html;
        expires 5m;
    }

    # 404 页本身可禁止直接访问与索引（已带 meta robots=noindex）
    # location = /ai-short-drama/404.html { internal; }
}
```

说明：

- **404 页**：`404.html` 与 `en/404.html` 内联了一段脚本，根据 `location.pathname` 中是否包含 `/ai-short-drama/` 计算 `<base href>`（找不到时回退 `./`），因此无论用户访问的是 `/ai-short-drama/a/b/c` 还是 `/ai-short-drama/en/x/y`，页面样式、脚本与返回链接都能正确解析。说明：浏览器预加载扫描器可能在 `<base>` 生效前按错误路径预取少量相对资源（样式、脚本、小剧灵图片，各一次 404）；这些请求无害，页面仍会按 `<base>` 正确加载。若希望英文路径命中英文 404，可在 nginx 中为 `/ai-short-drama/en/` 增加单独的 `error_page 404 /ai-short-drama/en/404.html;`；只配中文 404 也能正常工作（中文 404 页面提供 English home 入口）。
- 如需把站点的英文 404 只在 `/en/` 下生效，请保证 nginx 对 `/ai-short-drama/en/...` 的未知路径返回 404 状态码并内部重定向到 `en/404.html`。
- HTML 页面缓存时间建议保持较短（如 5 分钟），静态资源可 7 天；若使用 CDN，发布后请刷新 HTML。
- 若启用 HTTPS 强制跳转，请保持相对链接即可，无需修改页面内容。
- 所有页面 HTML 均小于 80 KB（未压缩约 14–75 KB），gzip 后更小；每张 SVG 图表均小于 30 KB。

## 内容维护

- **页面是直接维护的静态 HTML**（中英文各 6 页：`index / about / changelog / install / usage / 404`）。修改文案或锚点时，请同步修改对应英文页面。
- **锚点约定**（站内搜索与页脚会直接跳到这些 `id`）：
  - 首页：`#top #film #pipeline #modes #governance #start`
  - 项目介绍：`#positioning #principles #objects #modes #architecture #consistency #gateway #security #stack`
  - 版本日志：`#v136 #v135 #v134 #v133 #v132 #v131 #v130 #v121 #v120 #v110 #v100`
  - 安装文档：`#prerequisites #oneclick #quickstart #env #storage #providers #structure #troubleshooting`
  - 使用说明：`#workflow #modes #roles #billing #export #captions #switches #endpoints #api #faq #readme`
- **搜索索引**：`assets/js/search-data.js` 导出 `window.SITE_SEARCH = { zh: [...], en: [...] }`。每条为 `{ title, url, section, text, keywords }`；`url` 为相对站点根的路径加锚点（英文条目前缀 `en/`）。新增/删除页面或锚点时请同步更新，并运行 `check_site.py` 校验锚点存在；当前每个语言 42 条，`check_site.py` 上限已调整为 60 条，后续发版请定期裁剪过旧 changelog 条目。
- **i18n**：页脚阅读数文案通过 `data-i18n="post.readA"` / `"post.readB"` 由 `main.js` 翻译（中文：阅读 / 次 👀；英文：Read / views 👀）。其余页面文案为静态双语。
- **参考 README**：`README.project.md` 是仓库根 `README.md` 的完整副本（中文原文），供站内 [usage.html](usage.html#readme) 的“参考 README”链接离线查阅；仓库 README 更新后请同步复制：

  ```bash
  cp README.md site/README.project.md
  ```
- **发布影片**：首页 `#film` 使用 `assets/media/cinetic-launch.mp4` 与 `cinetic-poster.png`；更新影片时从仓库 `docs/media/cinetic/out/` 重新复制同名文件即可，保持 `<video>` 的 `controls preload="none" playsinline poster="..." width="1280" height="720"`（无 `autoplay`）。
- **sitemap.xml / robots.txt**：域名或页面增减时同步更新；`robots.txt` 中的 Sitemap 为绝对地址 `https://package.erik.xyz/ai-short-drama/sitemap.xml`。
- **OG 图**：全部页面 `<meta property="og:image">` / `twitter:image` 使用 `assets/img/og-zh.png` / `og-en.png`（1200×630 PNG，兼容主流社交平台）；同名 SVG 作为可编辑源文件保留，`check_site.py` 校验 PNG 尺寸与 SVG viewBox。

## 上线前必须替换的占位内容

- **赞赏二维码尚未配置真实收款码**：中文 `assets/img/zh/donate-{wechat,alipay}.svg` 与英文 `assets/img/en/donate-{wechat,alipay}.svg` 仍为示意占位文件（校验脚本要求这些文件存在），但各页面赞赏弹窗已移除占位二维码展示，改为联系 `erik@erik.xyz`。获得真实收款码后：用真实图片覆盖同名文件（保持约 420×500 比例），再把各页 `#donate-modal` 的 `.donate-body` 恢复为二维码网格（`class="zoomable"`、`alt` 使用真实描述，移除“示意占位”文案）。中英文图片集相互独立，可分别放置不同收款码。
- 其余图表（pipeline、architecture、modes、consistency、model-gateway、security）均为产品与架构信息图，中英文各自独立；内容若随文档更新，请同步更新对应 SVG 的 `<title>` / `<desc>` 与页面 `alt`。
- 站点当前描述的是 **v1.3.7（2026-12-28）**：v1.3.7 为安全、计费、可靠性与运维加固：关闭 nginx /upload/ 免签读取旁路（上传代理 :8090 仅 POST/PUT 并拒绝匿名读取）；真实 LLM/ASR 适配器按实际用量与成本结算并接入预扣 / 结算 / 释放，直接扣费补齐租户冻结、每日上限、三级预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册独立限流（20/15 分钟/IP），管理员白名单始终要求引导令牌，SMTP 失败返回 502；脚本 / 分镜入队失败补偿与 503，并发脚本导入标记旧任务 stale 且不覆盖新剧本，废弃上传定时清理并删除对象 / 退还配额，字幕时长与音频大小上限，渲染 2400s 租约 + claim token 防旧 worker 覆盖；Compose 重启 / 日志 / 资源限制，CI 在 push / PR 运行并纳入站点与 Compose / shell 校验，移动导航无 JS 与焦点顺序修复，站点披露不含前端工作台。无数据库迁移，OpenAPI 91 paths / 120 operations（info.version 1.3.7），14 个 Compose 服务不变；此前 v1.3.6 为文档 / 规划发布——新增大数据分析链路实施计划（Flink 直写 Doris `doris_direct` 与 Flink + Paimon + Doris `lakehouse` 两种模式，默认关闭，13 项 / ≈14.5 人日，P2 backlog 扩展 T9；三层默认关闭：`ANALYTICS_MODE=off`、平台开关 `analytics_warehouse` `default_enabled=False`、独立 Compose `analytics` profile；只读 `erik_ro`、租户隔离、导出审计、不落 PII），同步文档、OpenAPI 版本 1.3.6 与静态站点；无后端运行时 / 迁移 / API 契约变更。此前 **v1.3.5（2026-12-27）**：完成账号恢复、SMTP 邮件投递与可复现构建加固——新增 `POST /api/v1/auth/verify-email/bootstrap`（`X-Admin-Bootstrap-Token`，写入 `auth.admin_bootstrap_verified` 审计）、可选 `SMTP_*` 适配器（未配置时 `ConsoleMailer` 仅记录主题）、`/readyz` 失败日志与数据库 3 秒连接超时、`backend/uv.lock` 入库与 `uv sync --frozen`、Dockerfile/Compose 健康检查口径对齐；静态站点补充 CSP / HSTS / X-Frame-Options / Permissions-Policy 安全头、搜索弹窗 ARIA 与背景 inert、移动导航 Esc 与焦点归还、灯箱焦点归还、影片文字稿，`site/tools/check_ui.py` 扩展至 53 项通过并支持 `--require-browser`，生产镜像排除测试工具；v1.3.4 的安全与就绪加固、v1.3.3 的一键安装运行链路修复与手动触发 CI、v1.3.2 的一键安装脚本（`./deploy/scripts/install.sh`）、v1.3.1 的 8 个运行时业务开关、v1.3.0 的视频导出与语音字幕 / 文字叠加、v1.2.x 的计费核心、限流与双对象存储继续可用。静态站点聚焦已发布能力与版本记录；首页 / 项目介绍 / 使用说明另含 AI 视频生成规划（v1.4–v1.6：图生视频 G5a–G5c / G7 / G12 / L3，当前仅 mock / 默认视频适配器）说明。发版时请同步更新首页首屏徽标、版本日志、安装 / 使用文档说明、搜索索引与 `README.project.md`。

## 交互与可访问性要点

- **搜索**：导航栏搜索按钮、`/` 键、`Ctrl/⌘ + K` 打开；本地过滤 `window.SITE_SEARCH`，支持标题/章节/关键词/正文匹配与高亮，结果跳转 `url#section`；`Esc` 或点击遮罩关闭，`↑/↓/Enter` 键盘操作，combobox/listbox ARIA 语义、空结果清理 `aria-activedescendant`、焦点陷阱与焦点归还；打开弹窗时背景区域设置 `inert`。
- **灯箱**：所有 `.zoomable` 图片（含赞赏二维码，位于 `<button class="qr-wrap">` 内）点击打开；支持 `+ / − / 重置` 按钮、滚轮缩放、点击图片在 1× / 2× 间切换、拖拽平移；`Esc` 或点击背景关闭，背景滚动锁定，焦点归还触发元素。
- **返回顶部**：仅显示小剧灵奔跑图（`pet-run.svg`）的固定圆形按钮，无可见文字，`aria-label` 为“返回顶部 / Back to top”；滚动超过约 300px 出现，平滑滚动。
- **移动端**：≤960px 导航折叠为汉堡菜单（`aria-expanded`、`aria-label` 同步，`Esc` 关闭并归还焦点）；首屏高度使用 `100svh`，标题、CTA、数据条与视觉板在手机视口内完整可见；触控目标 ≥ 44px。
- **减少动效**：`prefers-reduced-motion: reduce` 时关闭 Three.js 背景、滚动显现动画与平滑滚动。
- **无 JS 降级**：页面为服务端渲染好的静态 HTML，禁用 JS 仍可完整阅读与导航；搜索弹窗、灯箱等增强功能不可用。

## 许可与署名

- 站点内容与图表对应仓库文档；作者：**艾瑞可 erik**（[https://erik.xyz](https://erik.xyz)）。
- 开源协议：**Apache License 2.0**（Copyright 2026 erikwang2013），协议原文见仓库 [`LICENSE`](https://github.com/erikwang2013/ai-short-drama/blob/main/LICENSE)；站点页脚、项目介绍（`#stack`）、使用说明 FAQ 与搜索索引均有入口。
- 商业授权：企业授权、白标 / 私有化定制或其他条款咨询请联系 **erik@erik.xyz**（站点页脚、项目介绍 `#stack`、使用说明 FAQ 均有入口）。
- 发布影片（`assets/media/cinetic-launch.mp4` / `cinetic-poster.png`）：画面由代码逐帧渲染（Skia），采用 Cinetic Studio「Cinetic v3」方法（作者 Leonxlnx，MIT License，© 2026 Leonxlnx，<https://github.com/Leonxlnx/cinetic>，未使用 Remotion 套件）；配乐 100% 原创合成（无采样、无第三方音频）；小剧灵取自项目自有 SVG。影片源码、分镜表与重建说明见仓库 [`docs/media/cinetic/`](https://github.com/erikwang2013/ai-short-drama/tree/dev/docs/media/cinetic)。首页以原生 `<video controls preload="none" playsinline poster="...">` 嵌入（约 7.1 MB 仅用户点击播放时加载，封面图约 227 KB），无自动播放。
- 源码仓库：[https://github.com/erikwang2013/ai-short-drama](https://github.com/erikwang2013/ai-short-drama)（导航栏、页脚、安装文档快速开始、404 页与搜索索引均提供入口）。
- `assets/vendor/three.min.js` 为 Three.js r128（MIT License，© three.js authors）。
- 页脚 busuanzi 访问统计脚本来自 `//busuanzi.ibruce.info/busuanzi/2.3/busuanzi.pure.mini.js`（第三方服务，离线或被拦截时不影响页面其余功能）。
