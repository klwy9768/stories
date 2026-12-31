# Stories

[![CI](https://github.com/klwy9768/stories/actions/workflows/ci.yml/badge.svg)](https://github.com/klwy9768/stories/actions/workflows/ci.yml)

[English](README.md) | **简体中文**

一个**自托管的多角色 AI 聊天应用**：Flutter 客户端 + FastAPI 后端。

角色可以私聊、群聊、发朋友圈、主动联系；有长期记忆（向量检索）；语音合成带情绪识别与缓存；
支持多模型路由（DeepSeek / 豆包 / MiniMax / xAI）；管理后台与生活小程序（天气、记账、待办、纪念日、电台、余额）。
**数据安全是本项目的首要设计目标之一**，详见[安全与数据保护](#安全与数据保护)。

> 本仓库是**框架代码**：不含任何用户数据、模型密钥、签名密钥或第三方美术素材。
> 角色人设、提示词等业务内容由使用者在后台自行配置（仅离线 `DEMO=true` 演示模式内置 3 段虚构示例对话）。

**所有内置提示词均已做合规化处理**；使用者可以按需自行修改，但必须遵守所在地法律法规，
修改与使用产生的一切后果由使用者自行承担。

**界面与交互参照微信**：会话列表、聊天气泡、朋友圈、小程序、表情面板、微信绿等，详见下文
[界面与交互：参照微信](#界面与交互参照微信)。本项目与腾讯 / 微信官方**无任何关联**。

**作者**：刘晨宇 · [github.com/klwy9768/stories](https://github.com/klwy9768/stories)

**一台 1 核 1.5 GB、5 GB 磁盘的服务器就能跑**：不需要 GPU、Redis、消息队列或向量数据库，数据库就是一个 SQLite 文件。

**安装包**：仓库不附带预编译 APK（避免分发带令牌的安装包），请按下方步骤从源码构建；客户端源码不含任何令牌。

---

## 功能一览

| 模块 | 能力 |
|---|---|
| 私聊 | 多人格对话、流式轮询、多气泡分段、语音/图片/视频/表情、`[wait:N]` 模拟“离开一下” |
| 群聊 | 多角色同群、决策模型控制“谁说话/要不要说话”、角色间互聊、冷场复活、夜间免打扰 |
| 朋友圈 | 角色自动发圈、评论、回复评论、点赞 |
| 主动联系 | 沉默一段时间后主动开口（决策模型判定时机与话题） |
| 长期记忆 | 自动入库、向量 + 关键词混合检索、时间衰减、重排、主动回忆、遗忘曲线 |
| 语音 | TTS 合成（8 种情绪 + 音色微调）、分段混发、配额控制、内容哈希缓存；用户上传语音会校验音频头、独立限速，未发送时删除临时文件；语音转文字走 DeepSeek ASR（`/v1/tools/asr`），服务端用 ffmpeg 规范化为 WAV，失败自动回退旧多模态转述链路 |
| 媒体 | AI 出图 / 出视频、图片转述、视频理解、语音转写（DeepSeek ASR 优先，多模态回退） |
| 世界 | 跨角色共享的公开事件（防止角色之间见闻矛盾）+ 后端点线世界位置状态 |
| 小程序 | 服务端托管的 HTML 小应用（天气/记账/待办/纪念日/电台/余额），按 app 作用域票据，配额受限的 KV/事件存储，新增无需发版 |
| 管理后台 | 角色、消息、群聊、朋友圈、记忆、设置与日志 |
| 安全与数据保护 | 管理员登录 fail-closed（锁定期管理员也会被拒）、12h 作用域票据、上传结构与配额校验、请求体限制、SSRF 防护、CSP/XFO/nosniff、密钥不进源码/SQLite —— 详见[安全与数据保护](#安全与数据保护) |
| 运维 | 每日 / 每周 / 每月三级备份、对象存储归档、恢复演练、上游故障降级 |

---

## 极低的资源占用与成本

这个项目刻意**不引入任何重型基础设施**：没有 Redis、没有消息队列、没有向量数据库、不需要 GPU，
数据库就是 SQLite 一个文件。

| 资源 | 最低配置 | 推荐配置 | 说明 |
|---|---|---|---|
| CPU | **1 核** | 2 核 | 单进程 + 线程池；大部分时间在等模型 API 返回 |
| 内存 | **1.5 GB** | 2 GB | 长期聊天实测整机约 1 GB；角色越多占用越高，按角色数酌情增加 |
| 磁盘 | **5 GB** | 20 GB 起 | 镜像约 290 MB（含语音转码用 ffmpeg），系统 + Docker 约 2 GB，聊天媒体随使用增长 |
| 数据库 | 无（内置 SQLite） | — | 不需要单独部署 MySQL / PostgreSQL |
| 缓存 | 无 | — | 内存缓存 + 本地文件缓存 |
| GPU | 不需要 | — | 所有模型都走 API |
| 依赖服务 | 无 | 对象存储（可选） | 仅用于备份归档 |

**成本参考**：

- 一台 1 核 1.5 GB / 5 GB 磁盘的最低配 VPS 就能跑，常见价格约 **¥10–30 / 月**，部分厂商还有免费额度；
- 主要开销是模型 API 的**按量计费**，不聊天就不产生费用；
- 备份可选对象存储，每月通常几毛到几块钱；
- 不需要为数据库、缓存、GPU 单独付费。

换句话说：**一台最便宜的云服务器 + 按量付费的 API，就能长期跑下去。**

---

## 长期运行表现

以下是一台 2 核 1.8 GB 服务器上、连续 1 小时正常聊天场景的实际监控（含长轮询）。
数据来自**长期积累的真实使用量**，不是压测或空库演示。

| 指标 | 观测值 | 说明 |
|---|---|---|
| CPU | 2%–3%，峰值 <8% | 聊天时也基本在这个区间，大部分时间在等模型 API 返回 |
| 内存 | 整机约 950–1000 MB，曲线平稳 | 应用本身约 500 MB，其余是 Docker、云厂商 agent 与系统 |
| 网络 | 入站峰值约 7 Kbit/s，出站约 2 Kbit/s | 长轮询产生的周期性小流量 |

![长期运行监控：CPU、内存与网络](docs/images/long-run-monitoring.jpg)

*连续 1 小时的 CPU、内存与网络监控（正常聊天，含长轮询）*

**内存怎么分配**：应用约 500 MB（其中知识库与记忆的向量缓存约 150 MB）、Docker 约 190 MB、
云厂商安全监控组件约 150 MB、系统与 nginx 约 150 MB。

**角色越多，内存越高**：每个角色带约 900 条知识库时，常驻内存大约多 30–50 MB。
这个规模用 1.5–2 GB 足够；角色数量明显增加时，按每个角色 50 MB 左右预留。

结论：这是**长期聊天的典型状态**——CPU 和内存都很平，聊天带来的波动很小，也没有随时间爬升的迹象。
上面的数字来自真实部署，不是压测；高并发或多用户场景不适用（见[商用与多用户限制](#商用与多用户限制重要)）。

---

## 界面与交互：参照微信

客户端在**视觉与交互上刻意模仿微信**，目的是让用户零学习成本上手。

| 微信元素 | 本项目的实现 |
|---|---|
| 会话列表：置顶、未读红点、最后一条消息与时间 | `app/lib/main.dart` 首页列表 |
| 聊天气泡、时间分隔、语音条、撤回式长按菜单 | `app/lib/pages/chat_page.dart` |
| 表情面板：分类 Tab、搜索、最近使用、退格 | `app/lib/emoji_panel.dart` + `emoji_data.dart` |
| 朋友圈：九宫格图片、点赞、评论、回复 | `app/lib/pages/moments_page.dart`、`character_moments_page.dart` |
| 小程序中心：搜索、最近使用、我的小程序 | `app/lib/miniapps/miniapps_page.dart` |
| 微信绿 `#07C160`、底部四 Tab、白色卡片分组 | `app/lib/main.dart` 全局主题 |
| 相册 / 相机选择器 | 直接使用开源库 `wechat_assets_picker`、`wechat_camera_picker` |
| 小游戏：跳一跳、2048、三消、射击 | `app/lib/games/` |
| 通讯录式「仅聊天的朋友」「群聊」入口 | `app/lib/main.dart` |

**边界声明**：

- 本项目**不是**腾讯或微信的官方产品，与腾讯公司**无任何关联**，也未获得其授权或背书；
- 未使用微信的任何专有素材：界面图标为自绘（`app/lib/wechat_icons.dart`，原创路径），
  图片素材来自下述开源组件或由使用者自行提供；
- 「微信」「WeChat」是腾讯公司的商标，此处仅用于说明**设计参考来源**；
- App 自身显示的名称是 **Stories**（桌面图标、标题栏、底部首个 Tab 为「聊天」），
  不使用「微信」作为产品名或账号名；
- 模仿仅限于交互习惯与布局，不包含微信的通信协议、账号体系或任何闭源实现。

---

## 架构总览

```
┌─────────────────────────────┐
│      Flutter App (Android)   │
│  聊天 / 群聊 / 朋友圈 / 小程序 │
└──────────────┬──────────────┘
               │ HTTPS  X-App-Token
┌──────────────▼──────────────┐
│            nginx             │  TLS 终止、/admin Basic 认证、反代
└──────────────┬──────────────┘
               │ 127.0.0.1:8001
┌──────────────▼──────────────────────────────────────────┐
│                  FastAPI (单进程 + 线程池)                │
│                                                          │
│  main.py      路由 / 消息队列 / 群聊调度 / 朋友圈 / 管理端   │
│  ai.py        模型路由 / 系统提示词 / 群聊 / 主动联系 / 决策  │
│  memory_kb.py 记忆入库 · 混合检索 · 衰减 · 遗忘            │
│  media.py     TTS / 出图 / 出视频 / 视觉理解 / 转写        │
│  news.py      新闻抓取与清洗                              │
│  knowledge.py 知识库切片 · 向量 · 重排                     │
│  db.py        SQLite (WAL) 数据层                         │
└──────────────┬──────────────────────────────────────────┘
               │
    ┌──────────┴───────────┬───────────────┬──────────────┐
    ▼                      ▼               ▼              ▼
 SQLite               本地媒体目录      DashScope       DeepSeek / 豆包 /
 stories.db        media/ uploads/    向量 + 重排       MiniMax (语音/视频)
```

**设计取向**：单机、单进程、SQLite，够用且运维简单；所有外部依赖都可替换（模型走统一的
`ai._call_model` 路由层，存储走本地目录）。语音转写先用容器内 ffmpeg 把上传音频（如 App 的
`.m4a`）转成 16kHz 单声道 16-bit PCM WAV，按每块不超过 110 秒送 DeepSeek `/v1/tools/asr`；
识别失败、格式不支持或超过 10 分钟时自动回退原多模态转述链路。

---

## 目录结构

```
backend/                 后端
├── main.py              FastAPI 入口：路由、消息处理循环、群聊/朋友圈调度、管理端 API
├── ai.py                模型调用与全部提示词：系统提示词、群聊、主动联系、记忆抽取、分段
├── db.py                SQLite 数据层（建表、角色/消息/群/朋友圈/设置/记忆）
├── memory_kb.py         长期记忆：入库判定、向量化、混合检索、时间衰减、遗忘
├── media.py             TTS、出图、出视频、图片转述、视频理解、语音转写（DeepSeek ASR 优先）
├── knowledge.py         知识库：切片、embedding、rerank、双层检索
├── world_graph.py       AI 位置功能（点线世界）：地点图、移动推进、行程判定
├── netguard.py          出站 SSRF 防护：公网 IP 校验、连接固定 IP、重定向复检、大小上限
├── news.py              新闻：搜索、抓取、正文清洗
├── mailer.py            可选邮件通知（SMTP，默认关闭）
├── mini_balance.py      小程序后端：各模型平台余额查询
├── mini_weather.py      小程序后端：天气
├── parser.py            文本解析工具
├── logger.py            日志（文件 + 内存环形缓冲，密钥脱敏）
├── secrets_cfg.py       密钥读取（环境变量优先于本地 JSON 密钥文件）
├── admin/index.html     管理后台单页
├── miniapps/            生活小程序（HTML + JS，服务端托管）
└── test_*.py            回归测试

app/                     Flutter 客户端
├── lib/
│   ├── main.dart        入口与首页
│   ├── api.dart         HTTP 封装、URL 票据
│   ├── secrets.dart     访问令牌（默认空，通过 --dart-define 注入）
│   ├── local_db.dart    本地缓存
│   ├── pages/           聊天、群聊、朋友圈、记忆、设置…
│   ├── miniapps/        小程序 WebView 容器
│   └── games/           内置小游戏
├── android/             Android 工程（签名配置需自行生成）
└── pubspec.yaml
```

---

## 一条消息的完整链路

1. App `POST /api/chat/send`（带 `X-App-Token`）
2. `main.chat_send()` 落库用户消息 → 写入 `pending_tasks` 队列
3. 后台循环 `_process_one()` 取出任务：
   - `ai.build_system()` 组装系统提示词（静态规则在前、动态块在后、时间块收尾）
   - `memory_kb.retrieve()` 检索长期记忆 → 注入【你一直记得的重要的事】
   - 附加指令：联网结果、提醒插件（默认关闭，需自行配置提示词）等
   - `ai._call_model()` 按模型路由调用（DeepSeek 官方 / 豆包 / xAI）
4. `ai._parse_model_reply()` 解析 JSON：`reply` / `photo_prompt` / `voice` / `sticker` / `video_prompt` / `group_msg`
5. `main._dispatch_reply()` 分发：文字进分段队列、照片/视频走媒体生成
6. `ai.split_segments()` 把回复拆成多条气泡（AI 拆分 + 规则兜底）
7. 逐条写入 `pending_tasks`，App 通过 `/api/chat/messages?wait=true` 长轮询取回
8. 记忆异步入库：`memory_kb.index_scope()` 判定 → 向量化 → 落盘

---

## 记忆系统

| 环节 | 实现 |
|---|---|
| 入库 | 判定模型先过滤“完全无价值”的消息 → 批量 embedding → base64 float32 存 `vectors/` |
| 检索 | 查询扩展（可选）→ 向量余弦 ∪ 中文 bigram → 时间衰减 → 重排（候选 ≥ 阈值时）→ Top-N |
| 隔离 | 私聊记忆与群聊记忆分 scope 存储，群聊绝不注入私聊记忆 |
| 主动回忆 | 定时任务在合适的时机把旧记忆带进对话 |
| 遗忘 | 超过 `forget_days` 且低权重的记忆自动衰减清理 |

依赖：`qwen3.7-text-embedding`（向量）+ `qwen3-vl-rerank`（重排），均为可替换实现。

---

## 群聊机制

```
用户群消息 → 值不值得回应（确定性规则 + 决策模型）
          → 谁适合接话（逐角色概率）
          → 生成 1~2 条（问句/点名时最多 2 人）
          → 角色互聊链（最多 N 轮）
```

另有后台节拍：空闲时间 + 判定间隔 + 每日额度 + 夜间免打扰，共同控制“自动冒泡”的频率。

---

## 小程序（服务端托管）

内置 6 个生活小程序：天气、记账、待办、纪念日、电台、余额。

它们全部是**服务端托管的 HTML 页面**，App 只负责提供一个 WebView 容器。
新增或修改小程序**不需要发版**，重启后端即可生效。

### 目录结构

```
backend/miniapps/
├── manifest.json            清单：id / 名称 / 图标 / 颜色 / 描述
├── common/sdk.js            公共 SDK：作用域票据请求头鉴权 + API 封装
├── common/style.css         公共样式
├── weather/index.html       天气（双城、降雨提醒）
├── ledger/index.html        记账（随手记、月汇总）
├── todo/index.html          待办清单
├── anniversary/index.html   纪念日倒计时
├── radio/index.html         外部电台
└── balance/index.html       各模型平台余额
```

App 启动时请求 `GET /api/miniapps` 拿到清单，点击后加载
`/miniapps/<id>/index.html?token=<作用域票据>`。

### 鉴权链路

```
App / 管理凭据
   │  GET /api/ticket                     GET /api/ticket?scope=mini:<app>
   ▼                                               ▼
12 小时通用媒体票据                        12 小时按 app 作用域票据
   │                                               │
   ▼                                               ▼
只能访问 /media/、/uploads/                  /miniapps/<app>/index.html?token=票据
                                                   │
                                                   ▼
                                      sdk.js 用 replaceState 从地址栏清除 token
                                      之后只通过 X-App-Token 请求头发送
                                                   │
                                                   ▼
                         mini:<app> 票据：仅该 app 的 KV/事件 + 只读 chars/weather
                         balance 作用域：仅 GET /api/mini/balance
```

- 票据 **12 小时**过期，App 到期自动换新；
- **通用媒体票据**只能访问 `/media/` 与 `/uploads/`，不能访问 `/api/mini/*`、`/api/bootstrap`、聊天或管理端；
- 每个小程序使用独立的 **`mini:<app>` 作用域票据**（如 `mini:todo`）；后端会再次校验请求的 `app` 与票据 scope 一致，因此一个小程序的票据无法读写另一个小程序的数据（403）；
- 余额小程序使用独立的 `scope=balance` 票据，只允许调用 `GET /api/mini/balance`；
- 票据使用 HMAC-SHA256 签名；票据密钥首次启动时随机生成，保存为 `data/ticket_secret`（权限 `600`，不写进源码，重启不失效）；轮换该密钥会使所有已签发票据失效。

### 可用接口

| 接口 | 方法 | 权限 / 限制 |
|---|---|---|
| `/api/mini/chars` | GET | App/管理令牌或已签发的小程序作用域票据；只返回角色 `id` + 名字 |
| `/api/mini/kv` | GET / POST | App/管理令牌，或匹配的 `mini:<app>` 票据（通用媒体票据会被拒绝）。只允许白名单 `(app, key)` 组合；单值 ≤ 200 KB、嵌套深度 ≤ 10、单 app ≤ 64 行、全表 ≤ 1000 行且 ≤ 2,000,000 字符；超限/超配额返回 400/429，绝不静默截断 |
| `/api/mini/events` | GET / POST | GET 仅 App/管理令牌（票据拒绝）；POST 需 App/管理令牌或匹配的 `mini:<app>` 票据；只允许白名单 app，内容 ≤ 200 字；同 `app + content` 在 90 秒内去重（不依赖 `cid`）；事件表 5000 行硬上限滚动删除最旧，并保留 7 天自动清理 |
| `/api/mini/weather` | GET | App/管理令牌或小程序作用域票据 |
| `/api/mini/balance` | GET | 仅 `scope=balance` 票据或 App/管理令牌；60 秒缓存，强制刷新 10 秒防连点 |

### 写一个自己的小程序

1. 新建 `backend/miniapps/<id>/index.html`，引用 `../common/sdk.js`；
2. 在 `manifest.json` 的 `apps` 数组里加一条（id / 名称 / 图标 / 颜色 / 描述）；
3. 若新小程序需要 KV/事件，还需在 `backend/main.py` 的 `_MINI_KV_ALLOWED`、`_MINI_KV_SHAPES`、`_TICKET_MINI_APPS` 中登记 `<id>` 和允许的 `(app, key)` 组合（白名单是刻意设计，不是任意键值空间）；
4. 页面里用 `MINI.kvGet / kvSet / event / weather / api` 访问数据；
5. 重启后端，App 端无需更新；WebView 会自动申请 `mini:<id>` 作用域票据。

最小示例（使用内置白名单键）：

```html
<script src="../common/sdk.js"></script>
<script>
  MINI.kvGet('todo', 'items').then(function (r) {
    document.body.textContent = '待办数量：' + ((r.value || []).length);
  });
</script>
```

### 安全边界

- WebView 只允许同源 HTTPS 导航（本地调试放行 `localhost` / 模拟器地址），`javascript:`、`file:`、`data:` 与外部域名一律拦截；
- 页面拿不到 App 长期令牌或管理令牌；每个页面只拿到自己的 12h 作用域票据，服务端 handler 还会核对票据 scope 与请求的 app 是否一致；
- `chars` 只返回 id 和名字，不返回人设、记忆或聊天内容；
- 小程序页面对文本做转义，使用 `data-idx` + 事件委托而不是把数据拼进内联 JS，加载后从地址栏清掉 token，并受 `X-Frame-Options: SAMEORIGIN` 与 CSP `frame-ancestors 'self'` 保护。

---

## AI 位置功能（点线世界）

- 角色在由 14 个地点组成的点线图上活动（`backend/world_graph.py`），位置用连续坐标记录（1 坐标单位 ≈ 1 分钟步行），状态存在 `char_position` 表，重启不丢。
- **不在界面展示**：位置只作为后端状态，通过 `ai._world_context_text()` 注入聊天提示词（静止时“你现在在「家」”，移动中“正从「公园」前往「咖啡店」，已走 x 分钟，约 xx%”；半路改道会说明“刚在半路改了道”）。
- **对话计划**：最后一条消息后空闲 `travel_idle_secs`（默认 300 秒）触发一次 LLM 判定；没有新对话时每 `travel_rejudge_secs`（默认 1800 秒）重判；移动中不判、有待执行计划不判；全局最多 2 个并发判定（`world_graph._judge_sem`）。
- **移动**：判定返回 `{go, to, after_min, reason}`；到点（或立即）按“直线抄近路 / 经图节点”两种走法取更短者出发；移动中来了新计划立即从当前位置改道；到达写入 `position_logs`。
- **失败安全**：超时 / JSON 非法 / 地点不在列表 → 重试 3 次，仍失败不移动；支持中文地名，`家` 与旧称 `公寓` 都映射到 `apartment`。
- **判定模型**：OpenAI 兼容 `/chat/completions`，默认 opencode zen go `deepseek-v4.1-flash`。环境变量：`WORLD_GRAPH_KEY`、`WORLD_GRAPH_BASE`（默认 `https://opencode.ai/zen/go/v1`）、`WORLD_GRAPH_MODEL`；也可用 `OPENCODE_GO_*` 兼容名。
- **管理接口**（需 `X-Admin-Token`）：`GET /api/position?cid=`、`GET /api/position/logs?cid=&limit=`、`POST /api/position/plan`、`POST /api/position/judge`。
- 回归测试：`backend/test_world_graph.py`（不调用网络）。

---

## 安全与数据保护

**数据安全是本项目的首要设计目标之一。** Stories 把私聊、长期记忆、日常小程序数据（账本、待办、纪念日、位置）、媒体文件和模型 API 设置保存在你自己的服务器上，因此默认策略采用 **fail-closed**，并尽量缩小凭据暴露面。

### 管理员登录采用 fail-closed：管理员也会被锁在外头

- 管理员登录失败按两个维度限制：**单来源 IP 累计 5 次** 或 **全局累计 20 次** 即锁定管理员登录 **60 秒**；连续 5 分钟没有失败记录时计数自动清零。
- 任一锁生效后，**服务端会在校验口令之前直接拒绝所有登录请求——即使输入正确的管理员口令、即使是管理员本人，也一样被拒绝**，直到 60 秒锁到期；管理员没有任何后门可以绕过。
- **这是为了数据安全刻意做的设计。** 它防止攻击者在触发锁之后继续高速猜测口令，并明确选择“宁可暂时拒绝管理员登录，也不能让聊天记录、长期记忆、角色数据、模型配置和 API 密钥面临泄露风险”。代价是滥用触发锁后会出现最多约 60 秒的管理员登录不可用窗口；请在锁到期后重试，不要继续发送错误口令。
- 已经签发且未过期的管理令牌仍可使用到 **12 小时** TTL 到期，因此正在进行的后台操作不会被打断。
- 请始终按下方示例放在 nginx 后面，用 `$remote_addr` 覆盖 `X-Forwarded-For`，绝不要把 `8001` 端口直接暴露公网。锁状态保存在单进程内存中（本项目使用单个 uvicorn 进程）。
- 管理令牌使用 HMAC-SHA256 签名，有效期 **12 小时**，保存在 `sessionStorage`（关闭标签即清除，不用 `localStorage`），不会进入 URL/query；后台媒体链接改用 `/api/ticket` 签发的 12 小时票据。
- `/admin/api/*` 在参数校验之前就强制校验 `X-Admin-Token`，匿名请求直接 401，无法探测参数结构。

### 其他安全默认项

- **作用域票据**：12 小时通用媒体票据只能访问 `/media/`、`/uploads/`；每个小程序使用独立的 `mini:<app>` 票据，只能访问自身白名单 KV/事件及只读 `chars/weather`；余额使用 `scope=balance`。普通 `/api/*` 只接受请求头凭据，不接受 query token；`/api/mini/*` 为兼容旧链接/旧 SDK 仍接受 query 里的作用域票据（当前 SDK 会改放到请求头），`/media/` 与 `/uploads/` 为直接 URL 接受 query 凭据（旧版 App 的媒体 URL 仍兼容 query `APP_TOKEN`）。
- **上传防护**：图片同时校验魔数与文件结构（PNG 块/CRC、JPEG SOF/SOS/EOI、GIF/WEBP/BMP/HEIC）；音频/视频校验容器头；上传按 1MB 分块流式写入并设置硬上限；用户语音上传有独立配额（每角色 12 次/分钟、300 次/天），未建立消息引用的临时文件立即删除；非内联媒体强制 `Content-Disposition: attachment` + `application/octet-stream`。
- **请求限制**：解析前中间件预检请求体（`/admin/login` 16 KB、`/api/mini/*` 512 KB、普通 JSON 2 MB、multipart 105 MB），口令长度 ≤ 1024；KV 嵌套深度 ≤ 10 并有行数/字节配额；事件按内容+时间窗口去重并有 5000 行硬上限。
- **安全响应头**：CSP（`frame-ancestors 'self'`、`connect-src 'self'` 等）、`X-Frame-Options: SAMEORIGIN`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`Permissions-Policy`，后台页面加 `Cache-Control: no-store`；nginx 设置 `server_tokens off`，下面的 nginx 示例还启用了 HSTS 与按来源 IP 的 `limit_req` 限速。
- **SSRF 防护（`backend/netguard.py`）**：仅允许 `http/https` 且必须解析到公网 IP（拒绝环回、私网、CGNAT、链路本地、IPv4-mapped 私网、保留/组播等）；重定向每一跳重新校验；TCP 连接固定到校验过的 IP（HTTPS 仍按原域名做 SNI 与证书校验）；禁用环境代理；所有抓取响应都有字节上限。
- **密钥管理**：所有 API Key 只从环境变量或本地密钥文件（建议 `chmod 600`）读取；Anysearch 搜索密钥与云 AK/SK 绝不回显到浏览器、绝不写入 SQLite（`search_api_key`、`volc_ak/sk`、`aliyun_ak/sk` 在管理接口中只返回是否已配置/掩码，写入时直接丢弃）。日志对常见密钥形态脱敏。`secrets.env`、密钥文件和 `data/` 均被 git 与 Docker 构建排除。
- **运行隔离**：Docker 镜像以非 root **UID/GID 10001** 运行，不包含测试或探针文件，基础镜像固定 digest，所有持久化数据放在明确挂载的数据卷中。回归测试见 [开发与测试](#开发与测试) 与 `backend/test_security*.py`。

---

## 部署

### 0. 准备

- 一台 Linux 服务器（**1 核 1.5 GB / 5 GB 磁盘起**）
- Docker 20.10+
- 一个域名（可选；先用 IP + 自签证书也能跑）

### 1. 拉取代码

```bash
git clone https://github.com/klwy9768/stories.git
cd stories
```

### 2. 写环境变量

创建 `secrets.env`（**不要提交到 git**）：

```ini
# 用 openssl rand -hex 16 生成后填入
STORIES_APP_TOKEN=<生成的访问令牌>
# 未配置时启动会生成随机口令并打印在日志中
ADMIN_PASSWORD=<足够强的管理员口令>
DEEPSEEK_API_KEY=<你的 Key>
# 可选：多个 Key 用英文逗号分隔（DEEPSEEK_API_KEYS=key1,key2）
ARK_API_KEY=<你的 Key>
DASHSCOPE_API_KEY=<你的 Key>
MINIMAX_API_KEY=<你的 Key>
MINIMAX_GROUP_ID=<你的 GroupId>
# 可选：不设置时首次启动自动生成并保存为 0600 密钥文件；
# 轮换它们会使所有管理令牌 / 票据立即失效
# ADMIN_TOKEN_SECRET=<生成的密钥>
# STORIES_TICKET_SECRET=<生成的密钥>
# 可选搜索 Key：只从环境变量/密钥文件读取，不回显、不写入 SQLite
# ANYSEARCH_API_KEY=<你的 Key>
# 可选：AI 位置功能（点线世界）行程判定模型，默认 opencode zen go deepseek-v4.1-flash
# WORLD_GRAPH_KEY=<你的 Key>
# WORLD_GRAPH_BASE=https://opencode.ai/zen/go/v1
# WORLD_GRAPH_MODEL=deepseek-v4.1-flash
```

生成随机令牌并保护密钥文件：

```bash
openssl rand -hex 16   # 用作 STORIES_APP_TOKEN
openssl rand -hex 32   # 用作 ADMIN_TOKEN_SECRET / STORIES_TICKET_SECRET
chmod 600 secrets.env
```

> `secrets.env` 只通过 `--env-file` 注入，不会打进镜像；请保持 `600` 权限、不要提交到 git，并放在数据卷之外（或仅 root 可读）。
>
> 镜像以 `--forwarded-allow-ips=*` 信任 nginx 反代传入的 `X-Forwarded-*`，避免 Docker 端口发布导致客户端 IP 识别与跳转 scheme 出错；请保持 `-p 127.0.0.1:8001:8001`（或 compose 内网）并由 nginx 覆盖 `X-Forwarded-For`，绝不要把 `8001` 直接暴露公网。

### 3. 构建并启动

镜像以非 root **UID/GID 10001（stories）** 运行。首次启动前（以及从旧版 root 镜像升级后）需要把数据目录交给该 UID：

```bash
sudo mkdir -p /srv/stories/data
sudo chown -R 10001:10001 /srv/stories/data
```

构建并启动：

```bash
# Dockerfile 固定基础镜像 digest，安装锁定版本的 Python 依赖，
# 并安装 imageio-ffmpeg（自带静态 ffmpeg，把 App 语音转成 WAV 供 DeepSeek ASR 识别）；
# 默认使用官方 PyPI，可用 build-arg 切换镜像源：
docker build -t stories-server .
# docker build --build-arg PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple -t stories-server .

docker run -d --name stories-server \
  --restart unless-stopped \
  --log-driver json-file --log-opt max-size=10m --log-opt max-file=3 \
  -p 127.0.0.1:8001:8001 \
  -v /srv/stories/data:/app/data \
  --env-file ./secrets.env \
  stories-server
```

数据全部落在 `/srv/stories/data`，删除容器不会丢数据。若宿主机目录对 UID 10001 不可写，容器会启动失败或无法写入数据库与密钥，请保持上面的属主设置。

健康检查（`/api/*` 都需要 App 令牌）：

```bash
curl -s -H "X-App-Token: <你的访问令牌>" http://127.0.0.1:8001/api/app_version
```

### 4. 反向代理与 HTTPS

nginx 示例（把 `example.com` 换成你的域名）：

```nginx
# API 按来源 IP 限速（超限返回 429）
limit_req_zone $binary_remote_addr zone=stories_api:10m rate=10r/s;

server {
    listen 443 ssl http2;
    server_name example.com;
    server_tokens off;

    ssl_certificate     /etc/letsencrypt/live/example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/example.com/privkey.pem;

    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    limit_req_status 429;

    # 默认请求体上限；仅上传路由在下方单独放宽。
    client_max_body_size 2m;
    client_body_timeout 30s;

    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        # 必须用真实对端覆盖客户端传入的 XFF，禁止 $proxy_add_x_forwarded_for 拼接伪造值
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;   # 长轮询需要更长的读超时
    }

    location ^~ /api/mini/ {
        client_max_body_size 512k;
        limit_req zone=stories_api burst=30 nodelay;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # /api/ 默认 2 MB 请求体上限 + 按 IP 限速
    location /api/ {
        client_max_body_size 2m;
        limit_req zone=stories_api burst=30 nodelay;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }

    # 大文件上传路由：仅这些具体端点放宽请求体上限
    location ~ ^/api/(favorites/upload|music/upload|moments/post)$ {
        client_max_body_size 105m;
        limit_req zone=stories_api burst=10 nodelay;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }

    location ~ ^/api/(chat/send_video|group/send_video)$ {
        client_max_body_size 55m;
        limit_req zone=stories_api burst=10 nodelay;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }

    location ~ ^/api/(character/avatar|chat/send_image|chat/voice|group/send_image|kb/upload)$ {
        client_max_body_size 12m;
        limit_req zone=stories_api burst=20 nodelay;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }

    # 管理后台额外加一层 Basic 认证
    location /admin {
        auth_basic "admin";
        auth_basic_user_file /etc/nginx/.htpasswd;
        client_max_body_size 15m;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location = /admin/login {
        auth_basic "admin";
        auth_basic_user_file /etc/nginx/.htpasswd;
        client_max_body_size 16k;
        client_body_timeout 15s;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```
示例已启用 **HSTS**、按来源 IP 的 **`limit_req`** 限速（超限返回 `429`），并把 **`/api/` 默认请求体上限降为 2 MB**，仅上传路由单独放宽。`Dockerfile` 以 `--forwarded-allow-ips=*` 启动 uvicorn，确保经 Docker 端口发布时仍能信任 nginx 传入的 `X-Forwarded-*`；请保持 `8001` 只绑定 `127.0.0.1`（或 compose 内网）、用 `$remote_addr` 覆盖 `X-Forwarded-For`，绝不要把 `8001` 直接暴露公网——否则管理员登录的按 IP 限速与 `/admin` 跳转 scheme 都会出错。

申请证书：

```bash
sudo certbot --nginx -d example.com
```

> 公开版客户端**只信任系统 CA**，所以必须用正规证书（Let's Encrypt 即可）。
> 如果你坚持用自签证书，需要自行恢复客户端的信任逻辑。

### 5. 构建客户端

```bash
cd app
# 凭据通过 --dart-define 注入，不写入仓库文件
flutter pub get
flutter build apk --release \
  --dart-define=API_BASE=https://example.com \
  --dart-define=STORIES_APP_TOKEN=<你的访问令牌>
```

产物：`build/app/outputs/flutter-apk/app-release.apk`。APK 内的令牌可被提取，请只安装在自己的受信任设备上，不要公开分发带令牌的安装包。

如需 App 内更新，把 APK 放到 `<data>/uploads/Stories.apk`（访问路径 `/uploads/Stories.apk`），并写入
`<data>/app_version.json`，`GET /api/app_version` 才会提示更新：

```json
{"version": "1.0.1", "notes": "更新弹窗里显示的说明", "apk": "/uploads/Stories.apk", "sha256": "<APK 的 sha256>", "size": 12345678}
```

客户端会把 `version` 与内置版本比较，下载 `apk` 后校验 `size` 及 `sha256`（或 `md5`）再安装；两者都缺失时会拒绝安装。

### 6. 升级与回滚

```bash
# 数据卷始终保持 UID 10001 属主
sudo chown -R 10001:10001 /srv/stories/data

# 升级
git pull
docker build -t stories-server:new .
docker stop stories-server && docker rm stories-server
docker run -d --name stories-server --restart unless-stopped \
  --log-driver json-file --log-opt max-size=10m --log-opt max-file=3 \
  -p 127.0.0.1:8001:8001 -v /srv/stories/data:/app/data \
  --env-file ./secrets.env stories-server:new

# 回滚：先停掉并删除当前容器，再换回旧 tag
docker stop stories-server && docker rm stories-server
docker run -d --name stories-server --restart unless-stopped \
  --log-driver json-file --log-opt max-size=10m --log-opt max-file=3 \
  -p 127.0.0.1:8001:8001 -v /srv/stories/data:/app/data \
  --env-file ./secrets.env stories-server:old
```

数据库迁移在启动时自动完成，以加列/加表为主，不会破坏旧数据。

---

## 容灾与备份

### 数据安全基线

| 措施 | 说明 |
|---|---|
| SQLite WAL | `journal_mode=WAL` + `busy_timeout=5000` + `synchronous=NORMAL`，进程崩溃后可自动回放日志 |
| 单卷存储 | 数据库、媒体、向量、上传全部在挂载卷，容器随时可重建 |
| 非 root 运行 | 镜像以 UID/GID `10001` 运行，`/srv/stories/data` 需归属 `10001:10001` |
| 启动即校验 | 未配置 `STORIES_APP_TOKEN` 直接拒绝启动，不会以「零鉴权」状态裸奔 |
| 管理员登录 fail-closed | 单 IP 累计 5 次或全局累计 20 次失败即触发 60 秒登录锁（连续 5 分钟无失败时计数清零），锁生效时**所有人包括输入正确口令的管理员都被拒绝**；这是为了数据安全刻意选择的策略 |
| 作用域凭据 | 12h 媒体票据只能访问 `/media/`、`/uploads/`；每个小程序单独申请 `mini:<app>` 票据；管理令牌 12h 存 `sessionStorage`，不进 URL |
| 密钥保护 | `secrets.env` 只用于 `--env-file`；令牌密钥自动生成且权限 `600`；`ANYSEARCH_API_KEY`、云 AK/SK 只从环境变量/密钥文件读取，不回显不落库 |
| 表结构迁移 | 启动时按需 `ALTER TABLE` / 建表，老库可直接升级，无需手工改表 |
| 票据 / 管理密钥 | 自动生成并落盘（`data/ticket_secret`、`data/admin_token_secret`，权限 `600`），重启不失效、不写进源码；轮换即吊销旧票据/令牌 |

### 备份策略（参考实现）

| 频率 | 内容 | 保留 |
|---|---|---|
| 每日 03:00 | `stories.db` + 配置快照 | 30 天 |
| 每周日 04:00 | 全量（数据库 + 媒体 + 向量 + 上传） | 90 天 |
| 每月 1 日 04:30 | 全量归档 | 永久 |

- 备份上传到**私有**对象存储桶（开启版本控制），服务器本地只保留最近几份；
- 用生命周期规则自动清理过期备份，避免存储费用随时间失控；
- 媒体目录单独做**增量同步**（约 5 分钟一次），把 RPO 从「一天」压到「几分钟」；
- 具体时间与保留天数都可按自己的数据量调整，上面的数字只是经验值。

### 恢复演练

只备份不验证，等于没有备份。建议每季度做一次：

1. 把最近一份全量备份下载到临时目录；
2. 用该目录作为数据卷，在另一个端口启动一个临时容器；
3. 逐项检查：角色数量、最近 20 条消息、媒体文件可访问、小程序 KV 可读、记忆检索正常；
4. 验证通过后销毁临时容器。

### 上游故障时的降级

| 场景 | 行为 |
|---|---|
| 主模型 Key 额度用尽 / 限流 | 多 Key 轮换 + 冷却，自动切备用模型 |
| 向量 / 重排服务不可用 | 记忆检索退回关键词匹配，不阻塞回复 |
| TTS 上游失败 | 命中内容哈希缓存直接复用；未命中则本条不发语音，文字照常送达 |
| DeepSeek ASR 不可用 / 音频不支持 | ffmpeg 在本地规范化；ASR 失败或音频超过 10 分钟时回退原多模态转述模型链路 |
| 新闻源抓取失败 | 跳过新闻，不影响聊天 |
| 对象存储不可用 | 备份任务失败，但业务不受影响（本地卷仍可写）；需自行监控任务退出码 |

### 升级与回滚

- 镜像按版本保留，回滚只需切换镜像 tag 并重启；
- 数据库迁移以**加列、加表**为主，不做破坏性修改，旧代码仍可读新库；
- 回滚前先停写（暂停容器），避免迁移过程中产生半写状态。

---

## 配置

密钥读取优先级（高到低）：**环境变量 > `<data>/secrets.json` > `backend/secrets.local.json` > `~/.stories_secrets.json`**。
JSON 文件按 `~/.stories_secrets.json` → `backend/secrets.local.json` → `<data>/secrets.json` 的顺序加载，后加载覆盖先加载；环境变量始终优先。

| 变量 | 说明 |
|---|---|
| `STORIES_APP_TOKEN` | App 访问令牌（**必填**；未配置时服务拒绝启动，除非仅本地调试显式设置 `STORIES_ALLOW_NO_AUTH=1`） |
| `ADMIN_PASSWORD` | 管理后台登录口令；未配置时启动会生成随机口令并打印在日志中（生产环境请显式设置） |
| `ADMIN_TOKEN_SECRET` | 可选的管理令牌 HMAC 密钥；未设置时自动生成到 `data/admin_token_secret`（`600`）。更换后所有已签发管理令牌立即失效 |
| `STORIES_TICKET_SECRET` | 可选的 URL 票据 HMAC 密钥；未设置时自动生成到 `data/ticket_secret`（`600`）。更换后所有票据立即失效 |
| `ANYSEARCH_API_KEY` | 可选的 Anysearch Key；只从环境变量/密钥文件读取，不写入 SQLite、不回显到浏览器 |
| `DEEPSEEK_API_KEY` / `DEEPSEEK_API_KEYS` / `DEEPSEEK_BASES` / `DEEPSEEK_KEY_PIN` | DeepSeek 官方 Key（单 Key 或逗号分隔多 Key）、可选 Base、角色固定 Key。语音转写只使用官方 `deepseek.com` Base（`/v1/tools/asr`）；中转/自定义 Base 会跳过并回退多模态转述 |
| `ARK_API_KEY` / `ARK_API_KEYS` | 火山方舟（豆包）Key |
| `DASHSCOPE_API_KEY` / `DASHSCOPE_HOST` | 向量、重排、SystemOne 轻量判定兜底 |
| `MINIMAX_API_KEY` / `MINIMAX_GROUP_ID` | 语音合成、视频生成 |
| `XAI_API_KEY` / `XAI_PROXY` | 可选 xAI 模型（需要 SOCKS5 代理） |
| `VOLC_AK` / `VOLC_SK`、`ALIYUN_AK` / `ALIYUN_SK` | 可选余额查询凭据；只从环境变量/密钥文件读取，在管理接口中掩码显示 |
| `WORLD_GRAPH_KEY` / `WORLD_GRAPH_BASE` / `WORLD_GRAPH_MODEL` | 可选 AI 位置判定模型（也兼容 `OPENCODE_GO_KEY` / `OPENCODE_GO_BASE` / `OPENCODE_GO_MODEL`） |
| `STORIES_DATA_DIR` | 数据目录（镜像内默认 `/app/data`） |
| `STORIES_DB_PATH` | 可选的 SQLite 数据库路径覆盖（默认 `<STORIES_DATA_DIR>/stories.db`） |
| `STORIES_CORS_ORIGINS` | 可选的逗号分隔跨域来源白名单；留空则不挂载 CORS 中间件 |
| `STORIES_ALLOW_NO_AUTH` | 仅本地调试用；显式设为 `1` 会关闭 App 令牌校验，**生产环境绝对不要设置** |
| `STORIES_MAIL_CONF` | 可选的邮件通知配置文件路径（见下节） |
| `STORIES_FFMPEG` | 可选的 ffmpeg 可执行文件路径覆盖（语音转码用；镜像内已自带 `/usr/local/bin/ffmpeg`） |

---

## 邮件通知（可选）

用于把备份结果、定时任务失败之类的事件发到邮箱；**默认关闭**。

1. 复制模板到数据目录：

```bash
cp backend/mail_self.conf.example /path/to/data/mail_self.conf
```

2. 填入 `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASS`（邮箱授权码）和 `TO`（收件人）。
3. 发送：

```bash
cd backend
python mailer.py "备份失败" "2026-11-02 的备份任务退出码 1"
```

`SMTP_PASS` 或 `TO` 留空时功能自动停用，不会发起连接。配置文件含授权码，已加入 `.gitignore`，不要提交到仓库，并建议 `chmod 600`。可用 `STORIES_MAIL_CONF` 指向其他路径；`SMTP_*` / `TO` 环境变量会覆盖文件配置。也可以在代码里调用：

```python
import mailer
mailer.send("主题", "正文")
```

---

## 开发与测试

```bash
cd backend
python test_smoke.py          # 功能冒烟
python test_security.py       # 令牌 / 票据 / 上传 / 小程序 KV 安全回归
python test_security_vulns.py # Host / 登录锁 / 响应头回归
python test_security_hardening.py # 作用域票据、语音、深嵌套 JSON、图片结构、SSRF 等
python test_memory.py         # 记忆系统
python test_memory_regressions.py # 记忆 / 知识库回归
python test_media.py          # 媒体与本地 ffmpeg 转码实测（默认离线；RUN_MEDIA_API=1 才打真实接口）
python test_logging.py        # 日志（含密钥脱敏）
python test_mailer.py         # 邮件通知（离线）
python test_admin.py          # 管理端
python test_full_chain.py     # 全链路
python test_world_graph.py    # AI 位置地点图 / 移动
python test_audit_fixes.py    # 数据/媒体/记忆/HTTP 连接池审计回归（离线）
python test_voice_image.py    # 语音管线（默认离线；RUN_LIVE_AI=1 才打真实多模态接口）

# Flutter 客户端测试（在仓库根目录下）
cd ../app
flutter test
flutter test --dart-define=API_BASE=https://example.com
```

后端依赖统一单源维护在 `backend/requirements.txt`（含运行依赖、测试底层 `httpx` 与 `imageio-ffmpeg`），
`backend/requirements-dev.txt` 直接引用它，Dockerfile 也安装同一文件，避免 CI / Dependabot / 生产镜像版本漂移。

CI 运行 14 个离线后端脚本：`test_smoke.py`、`test_security.py`、`test_security_vulns.py`、
`test_security_hardening.py`、`test_memory.py`、`test_memory_regressions.py`、`test_world_graph.py`、
`test_media.py`、`test_logging.py`、`test_mailer.py`、`test_admin.py`、`test_full_chain.py`、
`test_audit_fixes.py`、`test_voice_image.py`；另外会构建 Docker 镜像并在镜像内验证非 root 用户、
`ffmpeg` 软链与真实 m4a→WAV 转码，并通过发布容器端口验证带 `X-Forwarded-Proto: https` 时
`/admin` 的跳转 scheme；并运行 Flutter 客户端任务（`flutter pub get`、`flutter analyze`、
带/不带 `API_BASE` 的 `flutter test`）。测试使用临时数据目录，不会碰生产数据。`test_media.py` 默认不联网，
需要真实出图/合成时设置 `RUN_MEDIA_API=1`。`test_media.py` 覆盖本地 ffmpeg 真实转码分块、语音转写分块、
DeepSeek `/v1/tools/asr` multipart 请求、错误码/多 Key 故障转移、非官方 Base 跳过和回退旧多模态转述链路。
`test_security_hardening.py` 覆盖管理员 fail-closed 锁（锁定期内管理员正确口令也被拒）、小程序作用域票据、
上传结构校验、语音生命周期和深嵌套 JSON 处理。
客户端测试覆盖 URL/票据辅助函数、API 请求与响应处理、`loadBase` 令牌持久化（含 `API_BASE` 编译包）、
`LocalDb` 脏检查与并发写盘队列、缓存清理、本地个人资料/最高分、开源许可页渲染和游戏大厅。

---

## 开源组件与致谢

本项目建立在以下开源项目之上，在此致谢。App 内「设置 → 开源许可」页面也列有主要运行时组件。

### 客户端（Flutter / Dart）

| 组件 | 许可证 | 用途 |
|---|---|---|
| [Flutter](https://github.com/flutter/flutter) / Dart | BSD-3-Clause | 跨平台框架与语言运行时 |
| [wechat_assets_picker](https://github.com/fluttercandies/flutter_wechat_assets_picker) | Apache-2.0 | 微信风格相册选择器 |
| [wechat_camera_picker](https://github.com/fluttercandies/flutter_wechat_camera_picker) | Apache-2.0 | 微信风格相机 |
| [photo_manager](https://github.com/fluttercandies/flutter_photo_manager) | Apache-2.0 | 相册读取 |
| [video_player](https://github.com/flutter/packages) | BSD-3-Clause | 视频播放 |
| [audioplayers](https://github.com/bluefireteam/audioplayers) | MIT | 语音消息播放 |
| [record](https://github.com/llfbandit/record) | BSD-3-Clause | 录音 |
| [flutter_local_notifications](https://github.com/MaikuB/flutter_local_notifications) | BSD-3-Clause | 本地通知 |
| [flutter_background_service](https://github.com/ekasetiawans/flutter_background_service) | MIT | 后台保活（长轮询收消息） |
| [webview_flutter](https://github.com/flutter/packages) | BSD-3-Clause | 小程序 WebView 容器 |
| [shared_preferences](https://github.com/flutter/packages) | BSD-3-Clause | 本地键值存储 |
| [path_provider](https://github.com/flutter/packages) | BSD-3-Clause | 沙盒目录 |
| [path](https://github.com/dart-lang/core/tree/main/pkgs/path) | BSD-3-Clause | 路径处理 |
| [http](https://github.com/dart-lang/http) | BSD-3-Clause | HTTP 客户端 |
| [crypto](https://github.com/dart-lang/core/tree/main/pkgs/crypto) | BSD-3-Clause | 哈希（文件校验） |
| [convert](https://github.com/dart-lang/core/tree/main/pkgs/convert) | BSD-3-Clause | 编解码 |
| [image_picker](https://github.com/flutter/packages) | Apache-2.0 | 系统相机/相册（备用） |
| [file_picker](https://github.com/vicajilau/flutter_file_picker) | MIT | 文件选择 |
| [open_filex](https://github.com/javaherisaber/open_file) | MIT | 打开下载的 APK / 文件 |
| [qr_flutter](https://github.com/theyakka/qr.flutter) / [qr](https://github.com/kevmoo/qr.dart) | BSD-3-Clause / Apache-2.0 | 二维码 |
| [cupertino_icons](https://github.com/flutter/packages/tree/main/third_party/packages/cupertino_icons) | MIT | iOS 风格图标 |
| [flutter_launcher_icons](https://github.com/fluttercommunity/flutter_launcher_icons)（开发依赖） | MIT | 生成启动图标 |
| [flutter_lints](https://github.com/flutter/packages)（开发依赖） | BSD-3-Clause | 静态检查规则 |
| Material Icons | Apache-2.0 | 图标字体 |

**以源码形式内置的插件**：

| 组件 | 许可证 | 说明 |
|---|---|---|
| `flutter_background_service_android` 6.3.1 | MIT © 2022 Eka Setiawan Saputra | 位于 `app/plugins/`，针对本项目的后台保活问题做了修改；原始许可证见该目录下的 `LICENSE` |

### 服务端（Python）

| 组件 | 许可证 | 用途 |
|---|---|---|
| [FastAPI](https://github.com/fastapi/fastapi) | MIT | Web 框架 |
| [Uvicorn](https://github.com/Kludex/uvicorn) | BSD-3-Clause | ASGI 服务器 |
| [Starlette](https://github.com/Kludex/starlette) | BSD-3-Clause | FastAPI 底层 ASGI 工具包 |
| [Pydantic](https://github.com/pydantic/pydantic) | MIT | 请求/响应模型 |
| [python-multipart](https://github.com/Kludex/python-multipart) | Apache-2.0 | 表单与文件上传解析 |
| [NumPy](https://github.com/numpy/numpy) | BSD-3-Clause | 向量存储与余弦相似度 |
| [httpx](https://github.com/encode/httpx) | BSD-3-Clause | HTTP 客户端（测试也依赖） |
| [opencc-python-reimplemented](https://github.com/yichen0831/opencc-python) | Apache-2.0 | 简繁转换（OpenCC 的 Python 实现） |

镜像内还安装 [`imageio-ffmpeg`](https://github.com/imageio/imageio-ffmpeg)（BSD-2-Clause，Python 封装，自带静态 FFmpeg 二进制）用于语音转码；
FFmpeg 本身按其构建启用的编解码器适用 LGPL/GPL 许可证。

### 第三方服务（非开源，需自行申请）

以下服务的**代码与模型不在本仓库内**，仅通过 API 调用；使用需遵守各自条款并自行承担费用。

| 服务 | 用途 |
|---|---|
| DeepSeek 开放平台 | 主对话模型、联网搜索接口、语音识别（`/v1/tools/asr`） |
| 火山方舟（豆包） | 主对话、判定、视觉理解、多模态转述回退 |
| 阿里云百炼 DashScope | 文本向量（embedding）、重排（rerank）、SystemOne 判定兜底 |
| MiniMax | 语音合成（TTS）、视频生成 |
| anysearch（可选） | 联网搜索的备用通道 |
| OpenCode Zen Go（可选，AI 位置默认判定模型） | 点线世界行程判定模型（`WORLD_GRAPH_*`） |
| Open-Meteo（免费，无需 Key） | 天气小程序的地理编码与天气预报 |
| 阿里云短信 / 余额接口（可选） | 小程序余额查询 |

### 设计思路参考

拒答清洗、回复分段、主动联系、联网搜索注入、记忆检索等模块的**实现思路**参考了社区公开的
提示词工程实践与作者早期的自用版本；本仓库中的代码均为重新实现，未包含上述来源的代码或素材。

内置小游戏同样是原创实现，玩法分别对应经典游戏：2048（原作为 Gabriele Cirulli，MIT）、
「跳一跳」、三消与纵向射击；未使用这些游戏的代码、图片或音频素材。

---

## 已知限制

- 单机单进程，不支持多实例横向扩展（SQLite + 进程内队列）
- 管理后台是共享口令，不是多用户体系；登录采用 **fail-closed**：单 IP 失败 5 次或全局失败 20 次后即锁定管理员登录 60 秒（连续 5 分钟无失败时计数清零），即使管理员输入正确口令也会被拒绝直到锁到期——这是为了数据安全刻意选择的策略（详见[安全与数据保护](#安全与数据保护)）
- 本项目本身不含 TLS：请在前面放 nginx/Caddy
- 模型供应商需自行申请 Key，费用自负
- 本项目不附带生产用的角色人设或素材（仅离线 `DEMO=true` 演示模式内置 3 段虚构示例对话），需自行创建

---

## 商用与多用户限制（重要）

本项目采用 **MIT 协议**，法律上允许商用、修改与再分发。但请务必注意：

**当前架构不适合直接用于多用户商用（SaaS）。**

| 限制 | 说明 |
|---|---|
| 单机单进程 | SQLite + 进程内队列，无法水平扩展；多实例会争抢同一个数据库文件 |
| 无多租户隔离 | 所有角色、消息、记忆都在同一份数据里，没有「用户」概念，无法按租户隔离数据 |
| 单一管理员口令 | 管理后台是共享口令，不是账号体系，无法分配给不同运营者 |
| 无计费与配额 | 没有计费、订阅、账单或按用户的配额/限流体系，模型费用由部署者统一承担 |
| 无审计与合规能力 | 没有操作审计、内容留存策略、实名体系 |

如果要做多用户商用，需要自行改造：更换数据库（PostgreSQL / MySQL）、引入独立消息队列、
实现租户隔离与鉴权、补齐计费与限流、增加审计与合规能力。这是一次不小的重构，
**不建议把当前版本直接开放给外部用户**。

单用户自用、家庭或小团队内部使用、二次开发原型，都没有问题。

---

## 内容说明

本仓库只提供**框架**，不附带任何角色提示词、人设或语料。

| 项目 | 仓库默认状态 | 说明 |
|---|---|---|
| 提醒插件（reminder） | **提示词与关键词全部留空，功能自动停用** | 需在「设置与日志 → 提醒插件」自行填写判断提示词、提醒提示词与关键词；任一为空时不会向模型注入任何指令 |
| 角色人设、知识库、语料 | **空** | 全部由使用者自行创建与导入 |
| 演示模式（`--dart-define=DEMO=true`） | `app/lib/demo_data.dart` 内置 3 段虚构示例对话 | 仅离线预览界面，不连接后端，不含任何真实用户数据 |
| 内置小游戏 / 小程序 | 中性 | 记账、待办、纪念日、电台、天气、余额 |

**为什么默认留空**：提示词属于业务内容，不同使用者的场景差异很大，交给使用者自行填写更合适；
同时便于每个人对自己配置的内容负责。

**所有内置提示词均已做合规化处理**：仓库中的系统提示词、记忆抽取、分段、群聊等模板均经过
中性化与合规化修改，不包含违法或露骨内容。使用者可以按自己的场景修改提示词，但**必须
自行确保修改后的内容符合所在地法律法规以及所使用模型服务的条款**；因修改或使用产生的
一切后果，由使用者自行承担。

**使用者的责任**：

- 自行确认所配置的角色内容、生成内容符合所在地法律；
- 自行确认符合所调用模型服务（DeepSeek / 火山方舟 / 阿里云百炼 / MiniMax 等）的使用条款；
- 若面向他人提供服务，还需自行完成内容审核、实名与备案等合规义务。

作者不对使用者配置的内容及其后果负责。

## 免责声明

本项目仅供技术学习与个人自用。所有内置提示词均已做合规化处理；使用者对提示词的任何修改
及由此产生的内容与后果负全部责任。使用者需自行确保其配置的角色内容、生成内容与所在地区法律、
以及所使用模型服务的条款相符。作者不对使用者的内容与行为负责。

## License

[MIT](LICENSE)

Copyright (c) 2026 刘晨宇 · https://github.com/klwy9768/stories

> MIT 允许商用；但当前架构不适合多用户商用，详见[商用与多用户限制](#商用与多用户限制重要)。
