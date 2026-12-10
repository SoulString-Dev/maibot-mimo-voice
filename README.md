# maibot-mimo-voice（MiMo TTS 语音回复）

把麦麦（MaiBot）的**纯文本回复**按策略换成 MiMo 语音条。开箱自带「理塘王」「可爱少女」与 MiMo 默认女角色音色，也可以换成自己的参考音频。

思路参考 [Ling-LA/ling-tts-bot](https://github.com/Ling-LA/ling-tts-bot)（MIT），本仓库重写了触发、文本清洗与工程细节，差异见下表。

## 它能做什么

- 语音条**替换**文字：命中的那条只发语音、不发文字；合成失败或超时回退文字，消息不会丢。
- 四种触发方式：随机抽签、随机 + 模型主动请求（默认）、语音优先、全量。
- 群聊 / 私聊各自独立的「全部 / 白名单 / 黑名单」放行策略（旧写法 `all / whitelist / blacklist` 仍兼容）。
- 管理员可私聊发 `/voice`（或 `/vc`）手动试听、查看状态、往指定群/QQ 发语音。
- 触发词：群里 @ 机器人（或私聊）说「用语音」这类词，这条回复就改用语音，不改消息内容。
- 可选「语音 + 文字并存」：回复拆成文字 + 语音两条消息（默认关，只发语音）。
- 内建定时语音：到点主动往指定群 / QQ 发一条语音（默认关）。
- 对外 API `voice_say`：其他插件或脚本可以直接要一段语音，也可指定会话发送。
- 对外 API 默认自带随机口令：`api.token` 留空就自动生成并持久化，私聊 `/voice status` 可查；也可把 `api.auth_enabled` 关掉来跳过校验（默认开）。
- 配置页全中文：12 个小节、77 个字段，另有 8 个列表项子字段（共 85 个可填项）都写了中文标签与说明。
- 本地曲库点歌：管理员把 mp3/wav/flac 入库存成「歌名」，群里或私聊 `/voice sing 歌名` 直接发语音条。
- 合成前清洗文本（表情、引号、波浪号、省略号、重复标点），并用风格指令压住音色漂移；英文默认只删 `ww` / `emmm` 这类复读口癖，`LLM`、`token`、`cos` 等真词原样朗读。

| 与上游的差异 | 原因 |
|---|---|
| 内置理塘王 + MiMo 默认女角色参考，`voice.preset` 写中文名切换 | 开箱就能出声；理塘王实测克隆距离中位 3.39 dB，比女声更稳 |
| 默认「随机+模型」+ `probability = 0.15` + 短句门槛 60 字 | 全量太吵；15% 下约每 7–10 条回复出一条，且模型可被点名开口，装好就能试听 |
| `temperature` 0.15、`style_instruction`、朗读前清洗文本 | 表情 / 引号 / 波浪号 / 省略号会让音高漂移 2–4 个半音并带来首尾爆音；清洗后 f0 抖动 σ 从 34.6 Hz 降到 5.5–13.6 Hz |
| 单次超时 25 秒、一条语音只发一次请求；超时/失败回退文字 | 账号级 TTS 并发名额只有 1，重复请求必被 429 拒（见「429 与超时」） |
| 并发 1 路，满了直接发文字（`skip_when_busy`） | 3 路并发把单路延迟推到 50–96 秒 |
| 参考音频只认插件目录 / 数据目录内的相对路径 | 防止配置被改成 `/etc/...` 之类的越界读取 |
| 不做音频缓存，只缓存参考特征与瘦身结果 | LLM 回复几乎不逐字重复；参考是固定输入，值得缓存 |

## 部署

### 从插件市场部署（推荐）

1. 打开麦麦 WebUI 的插件市场，搜「MiMo TTS」部署。
2. 先去 MiMo 开放平台拿 API Key（见下一节）。
3. 回到插件配置页，把 Key 填进 `mimo.api_key`，保存即热重载。`config.toml` 由运行时按插件声明的配置模型自动生成，**不需要**手动复制 `config.example.toml`。
4. 音色默认是内置 `理塘王`；想要年轻明亮的少女声切 `可爱少女`，想要 MiMo 官方女声切 `冰糖` / `茉莉`；想用自己的声音就按「换成自己的声音」准备文件。下拉里只有中文名。
5. 升级新版本后重启核心，插件目录里的 `config.toml` 与数据目录的 `references/` 都会保留。

### 第一次用：注册并获取 API Key

插件不自带模型，语音由小米 MiMo 开放平台的 TTS 接口合成，所以要先有 API Key（**没有 Key 插件会加载，但一条语音也发不出来**）。

1. 打开 <https://platform.xiaomimimo.com>，点右上角**登录**，用小米账号登录；没有账号先注册。
2. 进入控制台 <https://platform.xiaomimimo.com/console>，左侧找到 **API Keys**（也称「API 密钥」），点**新建**。
3. 复制 Key。**它只完整显示一次**，关掉页面就看不到了，丢了只能重建。
4. 回到麦麦：插件配置页 → `mimo.api_key` → 粘贴 → 保存。
5. 自检：核心日志应出现「MiMo 语音插件已加载：音色=…」；再让麦麦说一句话（触发方式见下文）。

- 接口地址默认 `mimo.api_base_url = "https://api.xiaomimimo.com/v1"`，不用改；用中转 / 自建网关时才改。
- 费用、免费额度与限流以平台定价页为准，插件侧只受 `general.timeout`、`mimo.max_concurrent` 影响。
- 也可以换别的兼容接口：把 `mimo.api_base_url` / `mimo.model` 改成对应服务商的值。

### 手动放进插件目录

1. 把仓库放进麦麦插件目录（如 `data/MaiMBot/plugins/maibot-mimo-voice`）。
2. 重启核心。首次加载时若没有 `config.toml`，运行时会按配置模型生成一份（值即默认值），之后按上面第 3、4 步填 Key、选音色。

维护与发版细节见 [`docs/MAINTAINING.md`](docs/MAINTAINING.md)。

依赖：`aiohttp`（插件运行时已自带）。只有用 `best_single` / `balanced` / `full_merge` 参考策略时才需要宿主机上的 `ffmpeg`。

## 内置音色

| `voice.preset` | 音色 | 说明 |
|---|---|---|
| `理塘王` | 理塘王 | 低沉、带口音的男声，约 4.8 秒参考（两句拼接）。克隆输出与参考的频谱距离中位 3.39 dB，比女声更稳 |
| `可爱少女` | 可爱少女 | 年轻、明亮、偏可爱的女声，约 8.4 秒参考（原样保留、不切不拼，仅峰值归一到 −3 dBFS；A/B/C 实测原样版离群值最少） |
| `冰糖` | MiMo 默认女角色 · 冰糖 | MiMo 官方预置女声，偏亮，约 2.9 秒参考 |
| `茉莉` | MiMo 默认女角色 · 茉莉 | 同系列女声，比冰糖略低、更柔和，约 3.2 秒参考 |
| `自定义` | 自定义 | 用 `voice.reference_path` 指向你自己的参考音频（放数据目录的 `references/`） |

配置下拉里只有中文名。旧写法 `keai` / `cute` / `bingtang` / `jasmine` / `litang` / `custom` 还能读，读进来自动换成中文名。

### 试听

用默认参数（`temperature 0.15`、默认风格指令、mp3）合成的两段样音（理塘王约 6 秒、可爱少女约 3.7 秒）；插件市场详情页可直接播放，GitHub 页面请点下面的链接：

**理塘王**：<audio controls preload="none" src="https://raw.githubusercontent.com/SoulString-Dev/maibot-mimo-voice/v0.8.1/samples/sample-litang.mp3"></audio>
[sample-litang.mp3](samples/sample-litang.mp3)

**可爱少女**：<audio controls preload="none" src="https://raw.githubusercontent.com/SoulString-Dev/maibot-mimo-voice/v0.8.1/samples/sample-keai.mp3"></audio>
[sample-keai.mp3](samples/sample-keai.mp3)

四套内置参考都是**合成音色**（不是真人录音），随插件分发在 `presets/` 下，加载时按版本清单校验、跳过体检与自动瘦身。
生成方式：先用 MiMo 预置音色生成采样，再跑 `tools/build_reference.sh`（升调 1.12、`atempo` 1.08、裁首尾静音）。

## 换成自己的声音

参考音频放**插件数据目录**的 `references/`（升级不覆盖；目录不存在时自动创建，启动日志会打印 `参考音频目录：…`）：

```
data/plugins/github.SoulString-Dev.maibot-mimo-voice/references/我的音色.wav
```

`voice.reference_path` 只写文件名；插件先找数据目录的 `references/`，再找插件根目录。参考要 2–5 秒、安静环境、单人干声——超长或静音偏多时插件会自己切句拼接（`voice.auto_prepare_reference`）。

要调音高 / 语速，在**宿主机**上做：

```bash
# 例：升 12% 音高 + 提速 8%；tools/build_reference.sh 是它的封装（另做静音裁剪与淡入淡出）
ffmpeg -i source.wav -af "aresample=24000,asetrate=24000*1.12,aresample=24000,atempo=1.08" -ac 1 -ar 24000 reference.wav
```

> 实测参考升调后输出会跟着抬高（约 1.05×），所以"预置音色 → 升调提速 → 当参考"只需做一次。

```toml
[voice]
preset = "自定义"
reference_path = "我的音色.wav"
```

## 触发方式

| `trigger.mode` | 行为 |
|---|---|
| 随机+模型（默认，旧写法 `random_llm`） | 随机抽签照常，同时给 planner 暴露 `mimo_voice_say`，模型可以主动要求"这条用语音回" |
| 纯随机（旧写法 `random`） | 每条回复按 `probability` 抽签；抽中且不超过 `short_reply_max_chars` 才转语音（不暴露工具，最省 token） |
| 语音优先（旧写法 `llm_trigger`） | 默认语音优先，模型可调 `mimo_voice_text_reply` 把这一轮改回文字（代码、表格、链接等） |
| 全量语音（旧写法 `voice_only`） | 全部转语音（仍受 `max_text_length` 与放行策略约束） |

- 默认「随机+模型」：刚装好时不用等抽签，直接让麦麦"说一句"就能试听；「纯随机」只按概率抽签、不暴露任何模型工具。
- 同一聊天流在 `trigger.decision_ttl`（默认 10 秒）内复用上一次的抽签结果，避免连发多条时概率失真。
- **默认概率 0.15**：低于 0.1 几乎察觉不到，想更频繁调到 0.25–0.4、想安静降到 0.05；再叠加下面两条过滤，实际出语音比例会略低于这个数。
- `random_requires_chinese = true`（默认）时，随机抽中但清洗后仍含英文字母的改发文字（`token`、`LLM` 会被逐字母念）；模型主动请求、「语音优先」「全量语音」不受限制。两种模型工具只在对应模式下暴露。
- 两个加强项，**0.5.6 起默认都开**（不需要可在配置里关掉）：`trigger.mention_priority` 让被 @ / 点名后的下一条回复按 0.6 概率出声（一次性、90 秒过期，`@所有人` 不算）；`trigger.emotion_weighting` 让带感叹号、连续问号、波浪号、叠字、表情的回复按项加概率（每项 +0.04，最多 +0.2）。判定用**清洗前的原始回复**（清洗会把 `？？`、`～`、`…`、emoji 折掉），两者只影响抽签，不改写文本。

## 429 与超时

MiMo 的限制不只是 RPM / TPM：**每个账号的 TTS 并发名额只有 1**。2026-11-06 的实验（长文本起飞后 1 秒再发一条）证明：第二条无论同一句还是完全不同，一律在 0.34–0.40 秒内返回 `429 Too many requests`；上一条**完成之后**再发同一句则正常成功。

这解释了旧版的现象：客户端超时（20 秒）时，服务端那条仍在生成、仍占着名额（探针实测最长 72.7 秒才释放，生产日志最长成功耗时 33.0 秒），所以"超时后补发"必然撞 429，退避重试只是在白烧请求。

0.5.4 起的处理方式：

- **一条语音只发一次请求**：`general.timeout` 固定 25 秒，超时即回退文字；`timeout_mode`（p80 自适应）与 `retry_on_timeout` 两个配置项已删除。
- **不补发、不重试超时**：`mimo.retry_attempts` 默认 0，保留给 5xx / 网络错误场景；超时不属于可重试错误。
- **本地并发 1 路 + `skip_when_busy`**：自己已经有合成在跑时，新消息直接发文字，避免自己撞自己的名额。
- **25 秒的取舍**：实测成功请求里 20–25 秒区间为 0 条，25 秒与 20 秒等价；25–33 秒那 6% 的长尾主动放弃（给 40 秒它们也不会回来，只是白等）。

效果（11-06 13:30 → 11-07 21:47，32.3 小时）：32 条成功 / 4 条超时 / **0 次 429**；健康时段（每小时成功 p50 ≤ 8 秒）占比 93.1%。

## 手动命令（0.5.5）

管理员可以在**私聊**里用 `/voice` 或 `/vc` 手动控制，不经过 LLM：

| 命令 | 作用 |
|---|---|
| `/voice on` / `/voice off` | 开关**当前私聊会话**的自动语音（命令只能在私聊用，所以只会切私聊）；进程内有效，重启复位（全局开关仍是 `trigger.mode` 与放行策略） |
| `/voice test <文本>` | 立刻朗读这段文本，发到当前私聊（开 `keep_text` 时也发文字） |
| `/voice say <目标> <文本>` | 把语音发到指定群或 QQ（开 `keep_text` 时也发文字）；目标写群号 / QQ 号，也可用 `g群号` / `uQQ号` 指定类型 |
| `/voice status` | 版本、音色、触发参数、超时并发、本会话开关与近期合成耗时 |
| `/voice help` | 命令帮助 |

```toml
[commands]
enabled = true
# 可填多个：纯 QQ 号，或带平台的写法（qq:10000002）
admins = ["10000002"]
test_max_chars = 200
```

- **只在私聊生效**：群里发 `/voice` 只会回一句"请私聊"，不会执行、也不会进模型。
- 管理员列表留空时，命令会回「还没有配置管理员」，不会有人能用。
- `/voice say` 先找活跃会话，找不到再尝试新建；两种都失败会明确报错，不会静默丢消息。
- `test` / `say` 超过 `test_max_chars` 直接拒绝，不静默截断；命令回执是普通文字，不进模型上下文。

## 触发词（0.5.6）

群里 @ 机器人（或被点名）后，只要消息里出现配置的触发词，这条消息对应的回复就用语音；私聊不需要 @。

```toml
[triggers]
enabled = true

[[triggers.rules]]
word = "用语音"
mode = "任意"   # 任意 / 头 / 尾
```

默认已经带了一条「用语音 / 任意」，想加别的直接按行追加。

- **不是正则**：`word` 按字面匹配，配置里只选位置——`任意`（文本任何地方）、`头`（开头，允许前面先有 `@昵称`）、`尾`（结尾，忽略首尾标点）。
- 只决定「这一条回复用不用语音」：**不剥词、不改消息**，回复内容仍由模型正常生成。
- 命中窗口从收到消息算起，等于 `general.timeout + 10` 秒（默认 25 → 35 秒）；窗口内没出回复就作废，不会把之后无关的回复变成语音。
- 合成失败、超时、正在合成时，一律静默回退文字，不额外提示。
- 同一条消息里命中多条规则时取第一条；命令消息（以 `/` 开头）不参与匹配。
- 触发词优先于短句上限与「随机需纯中文」，但仍受放行规则与 `/voice off` 约束。

## 语音 + 文字并存（0.6.0）

默认只发语音（文字被替换）。想让同一条回复既保留文字又带语音：

```toml
[delivery]
keep_text = true
text_first = true   # true = 先文字后语音；false = 先语音后文字
```

文字是模型原始回复（未清洗），语音是清洗后的朗读版本，两者内容不完全相同。文字会等语音合成完再发，所以最坏情况下文字也要等 25 秒；合成失败时按 `fallback_to_text` 处理（默认只发文字，不额外说明）。

文字和语音分**两条消息**发送：一条消息里混 `[文字, 语音]` 时，部分适配器只落地语音段（2026-11-16 线上实测），所以拆开。`text_first = false` 时文字在语音之后约 1.5 秒补发。

自动转换、`/voice test`、`/voice say`、定时语音都吃这个开关；对外 API 不带文字（调用方自己决定怎么展示）。

插件自己发出的文字（并存文字段、命令回执、定时文字）会在 10 秒内被认出来并跳过转换，避免「文字又触发一次语音」导致同一条回复连出两三条语音。

## 定时语音（0.6.0）

内建定时表，到点主动往指定会话发一条语音。默认关闭：

```toml
[scheduled]
enabled = true

[[scheduled.entries]]
time = "08:30"
days = "每天"            # 每天 / 工作日 / 周末 / mon-fri / 1-5 / 1,3,5（1=周一，7=周日）
target = "g123456789"    # g 群号 / u QQ号；不带前缀先当群、再当私聊
text = "早上好，今天也要加油呀"
```

- `time` 为 24 小时制 `HH:MM`；`days` 支持中文别名、英文缩写与数字。
- 每条每天最多触发一次；重启后同一分钟内可能补跑一次。
- 目标会话用 `/voice off` 关掉语音、或正在合成上一条时，这条会跳过并记日志。
- `content` 目前只支持 `text`；留给未来「让模型现写一句」，填别的值会被跳过并告警。
- 最多 20 条；时间或星期写错的条目启动时告警并跳过，不影响其他条目。

## 对外 API（0.6.0）

其他插件可以调用 `voice_say` 要一段语音：

| 参数 | 说明 |
|---|---|
| `text` | 要朗读的文本（必填，受 `general.max_text_length` 限制） |
| `stream_id` | 给了就发送到该会话；不给只返回音频 |
| `return_audio` | 指定 `stream_id` 时，是否同时在结果里返回 base64 音频 |
| `token` | 必须原样传入当前口令（留空时自动生成，见下）；关掉口令校验（`api.auth_enabled = false`）时不需要 |
| `timeout_ms` | 可选。0（默认）= 沿用 `general.timeout`；否则 1000–130000，作为「排队 + 合成 + 后处理」的总预算，超时返回 `code=timeout` |

成功返回 `{"success": true, "seconds": 3.2, "audio_base64": "..."}`（发送成功且未要音频时不含 `audio_base64`）；失败返回 `{"success": false, "code": "...", "error": "..."}`。`error` 文案保持兼容，新调用方建议按 `code` 分支：

| `code` | 含义 |
|---|---|
| `api_disabled` | `api.enabled` 或 `plugin.enabled` 关闭 |
| `auth_failed` | `token` 不正确 |
| `empty_text` | `text` 为空 |
| `text_too_long` | 超过 `general.max_text_length` |
| `invalid_timeout` | `timeout_ms` 不是整数或不在 1000–130000 |
| `rate_limited` | 未到 `api.rate_limit_seconds` 间隔 |
| `empty_after_clean` | 清洗后没有可朗读内容 |
| `busy` | 已有合成占用名额且 `delivery.skip_when_busy = true` |
| `timeout` | 显式 `timeout_ms` 预算耗尽 |
| `synthesis_failed` | 上游/后处理失败，看 `error` |
| `send_failed` | 指定了 `stream_id` 但宿主发送失败 |

`timeout_ms` 只包住合成链路，不额外限制发送；不传时行为与旧版完全一致。宿主调用 API 时**不会带上调用方身份**，所以这里用共享口令而不是按插件 id 白名单。默认 `api.enabled = true`、`api.auth_enabled = true`、`token` 留空：插件首次启动会自动生成一个随机口令，写进插件数据目录的 `api-token.txt`，重启沿用；私聊 `/voice status` 可以看到它的明文，调用方把同一个值放进 `token` 参数即可。想固定口令就直接填 `token`；确实不需要校验（仅限完全可信的本机环境）就把 `api.auth_enabled` 关掉。全局限流 `api.rate_limit_seconds` 默认 5 秒。

## 唱歌点播（0.7.0）

把本地曲库里的歌当语音条发出来。一首歌最多 5 分钟（`max_duration_seconds`，5–1800 秒）、曲库最多 50 首、总容量默认 500 MB（`max_total_mb`），歌名最长 40 字、别名/标签各最长 24 字，mp3 / wav / flac 都可以，**不需要 ffmpeg**。点歌按「歌名精确 → 别名精确 → 标签精确 → 包含」取最高层匹配，`/voice sing 晴天` 不会被随机配成「晴天娃娃」。

**入库**（管理员，**只能私聊**）：先发音频——语音条、mp3/wav/flac 文件，或 QQ 文件消息——然后在 120 秒内发

```
/voice sing add 雨爱
```

插件会把音频写进数据目录的 `songs/` 下。同名（含别名）会被拒绝，要覆盖就改用 `addforce`：

（音频必须发在**同一个会话**里：先发到群里、再去私聊 `add` 认领会失败，提示「没收到音频」——这条是写死的，不提供跨会话认领。）

> **文件消息没有链接怎么办**：QQ 的私聊文件段只带 `file_id`、没有下载地址。插件会自己补——用 `api.call` 调适配器公开的 `message.get_friend/group_msg_history` 找回同名的 file 段，再调 `file.get_private/group_file_url` 换出下载地址（`songs.lookup_file_url`，默认开）。不需要改适配器；适配器不是 snowluma 版或没有这些 API 时，退回「只支持语音条」。

```
/voice sing addforce 雨爱
```

**点播**（所有人）：

```
/voice sing list          曲库清单（合并转发卡片，表头 + 每首歌一条、带序号）
/voice sing 雨爱          按歌名点歌，多个命中随机挑一首
/voice sing 下雨          ｜别名｜标签同样能命中
/voice sing random         随机一首（避开本会话最近放过的 3 首）
```

**定向发歌**（管理员，**只能私聊**）：把曲库里的一首直接发到指定群/QQ，目标写法与 `/voice say` 相同（`g群号` / `uQQ号` / 纯数字先群后私聊）：

```
/voice sing send g123456 雨爱      发到指定群
/voice sing random u10000002       随机一首发到指定私聊
```

目标会话必须在 `filters` 放行名单里、且没被 `/voice off` 关掉；定向发歌只对**发起命令的人**计冷却（30 / 10 秒），不限制同一目标多久能收一次——命令方是管理员，按可信处理。

**维护**（管理员，**只能私聊**）：

```
/voice sing set 雨爱 alias 下雨,雨天    全量替换别名（逗号全角/半角、顿号、空格都算分隔符）
/voice sing set 雨爱 tags 杨丞琳        全量替换标签
/voice sing set 雨爱 name 雨爱(现场版)  改名
/voice sing del 雨爱                   删除（只认歌名，文件移到 songs/.trash/，可手工找回）
```

规则：

- 歌名与别名在库内**唯一**；重名（比如同一首歌的两个版本）请改用标签区分。
- `add` / `addforce` / `del` / `set` / `send` 与 `test`、`say` 一样**只限私聊**；群里只放行 `list`、点歌和 `random`，群里发这几个命令会收到「这些命令只在私聊里可用」。
- `del` 只认歌名，避免拿别名误删；要删别名请先 `set ... alias` 改成只剩歌名。
- 冷却：同一会话 30 秒、同一人 10 秒（`sing_group_cooldown_seconds` / `sing_user_cooldown_seconds`）。
- 会话被 `/voice off` 关掉后点歌直接拒绝；曲库不分群，跟随 `filters` 的群聊 / 私聊放行名单。
- 收到的音频先落在 `pending/`（`pending/index.json` 兼作跨插件取音频的入口），1 小时过期或总量超 300 MB 按最旧清理，后台每 10 分钟扫一次；`songs/.trash/` 里删除的音频保留 7 天后自动清掉。临时池不拦截消息，其他插件仍能拿到原文。

> **版权**：只放你自己有权使用的音频。请确保你保障了原作者的音乐著作权及许可协议——本插件不提供任何下载或转存能力。

### 意图层：不用打命令也能点歌

命令不是唯一入口。群里**被 @ 或点名**后说「唱一首雨爱」，插件会把曲库候选注入这一轮的模型上下文，由模型判断要不要播；决定要播就调用 `mimo_voice_play_song` 工具，语音条由插件直接发出（模型不用念歌名，也不会说自己会唱）。私聊不用 @。

触发规则是**正则**，配置页里直接写（`songs.intent_patterns`，一行一条，Python `re` 语法），默认只有一条：

```toml
intent_patterns = ["(?:唱|来|放|点)一?(?:首|个)"]
```

「唱一首」「来一个」「放首」「点个」都命中；想加「我想听」就追一行 `"我想?听"`。写错的正则会被跳过并在日志里告警，不会让插件起不来。相关配置：

| 配置项 | 默认 | 说明 |
|---|---|---|
| `intent_patterns` | `["(?:唱|来|放|点)一?(?:首|个)"]` | 触发正则，一行一条 |
| `intent_names` | `[]` | 额外算作「点名」的称呼；bot 昵称与 `alias_names` 会自动从宿主配置读，这里补黑话 |
| `require_mention` | `true` | 群里必须被 @ 或点名；关掉后正则命中就注入（误触发会变多） |
| `intent_candidates` | `5` | 最多给模型看几首候选 |
| `random_patterns` | `["(?:随机|随便|任意)(?:唱|来|放)?(?:一)?(?:首|个)"]` | 随机点歌正则；命中后模型调用 `mimo_voice_play_random`，从曲库随机发一首（避开本会话最近 3 首） |

把 `intent_patterns` 清空（或只留空行/空串）表示**显式关闭**意图层，不会再回退默认正则；只有「写了但全写错」才会退回默认并告警。

注入只在命中后发生一次，同一会话 30 秒内不重复注入；上一轮注入的提示会在下一次 planner 请求前清掉。播放工具（`mimo_voice_play_song` / `mimo_voice_play_random`）只有在**这一轮命中了意图、且曲库非空**时才暴露给模型；没命中、曲库为空、或 `/voice sing` 没开时都藏起来——否则模型会自己找机会放歌（0.7.0 早期没这层门控，线上确实发生过一次没点歌也播了，`a4a50fa` 起修掉）。

## 群聊 / 私聊过滤

两者互不影响，例如"群聊只放行一个群、私聊全放行"：

```toml
[filters]
group_mode = "白名单"
group_ids = ["123456789"]
private_mode = "全部"
```

`group_mode` 与 `private_mode` 都不是「全部」时，插件会记录入站消息的群号 / 对方 QQ 号（`chat.receive.before_process`），出站时按名单判断；两者都是「全部」时不记录，零额外开销。（旧写法 `all` / `whitelist` / `blacklist` 仍兼容，加载时换算成中文。）拿不到对方身份时（映射过期等）一律保持文字，不误放行。

## 为什么需要 `api.call` 能力（商店审核说明）

0.7.0 的「文件入库」需要音频的下载地址，但适配器把 QQ 文件消息转成文本时只给文件名与大小
（`[文件] yuai_cover_f0.mp3，大小: 5594426`），没有 url。插件因此声明了 `api.call`，在**用户主动执行**
`/voice sing add`、且当前会话里刚发过音频时，调用适配器自己的公开 API 补地址：

1. `adapter.napcat.message.get_friend_msg_history` / `get_group_msg_history`：取最近几条消息，按文件名与大小找到那个文件段，拿到 `file_id`；
2. `adapter.napcat.file.get_private_file_url` / `get_group_file_url`：用 `file_id` 换一次下载地址。

只在入库瞬间调用，参数固定、不遍历历史、不读取聊天内容以外的信息；拿到的地址只用于下载这一个音频文件，
下载前还会校验域名与内网地址（见上文「松」与安全说明）。不开启唱歌点播（`songs.enabled = false`，默认）
时这些 API 一次都不会被调用。

## 配置说明（共 77 个字段 + 8 个列表项子字段，日常只需动前 12 项）

### 基础

| 配置 | 默认 | 说明 |
|---|---|---|
| `plugin.enabled` | `true` | 总开关 |
| `mimo.api_key` | 空 | MiMo 官方 API Key |
| `voice.preset` | `理塘王` | 音色：`理塘王` / `可爱少女` / `冰糖` / `茉莉` / `自定义`（后两者是 MiMo 官方预置女声；旧写法会自动换成中文名） |
| `trigger.mode` | 随机+模型 | 见「触发方式」（旧写法 `random_llm` 仍兼容） |
| `trigger.probability` | `0.15` | 随机模式下每条回复转语音的概率。低于 0.1 基本感知不到，太高会显得吵 |
| `trigger.short_reply_max_chars` | `60` | 随机转语音的字数门槛（0 = 不限制）；模型主动请求不受限 |
| `general.max_text_length` | `300` | 单条语音最多念多少字，超出按 `overflow_policy` 处理 |
| `general.timeout` | `25.0` | 单次合成超时（秒），固定值、超时不重发（见「429 与超时」） |
| `mimo.temperature` | `0.15` | 越低越稳；0.7 以上能听出"换人" |
| `voice.style_instruction` | 见模板 | 随请求发送的朗读风格指令，留空则不发 |
| `delivery.fallback_to_text` | `true` | 合成失败 / 超时时发文字还是拦截 |
| `delivery.skip_when_busy` | `true` | 并发路数占满时直接发文字，不排队 |
| `delivery.keep_text` | `false` | 语音之外同时保留文字（0.6.0，见「语音 + 文字并存」） |
| `delivery.timbre_match` | `true` | 音色对齐：按参考音频的频谱补偿每条输出（需要 WAV 参考，默认开） |
| `delivery.timbre_match_strength` | `1.0` | 音色对齐强度 0–1，补偿量限制在 ±6 dB；与参考差距 >8 dB 时按比例减弱 |

### 进阶

| 配置 | 默认 | 说明 |
|---|---|---|
| `plugin.config_version` | `0.8.1` | 配置版本号（内部使用，无需修改） |
| `mimo.api_base_url` | `https://api.xiaomimimo.com/v1` | 必须是 https 公网地址；写成内网/本机地址会回退官方地址并告警 |
| `mimo.model` | `mimo-v2.5-tts-voiceclone` | 也可用 `mimo-v2.5-tts`（预置音色） |
| `mimo.audio_format` | `mp3` | `mp3` / `wav`；开了任一音频后处理时自动改用 `wav`，此项实际被忽略 |
| `mimo.max_concurrent` | `1` | 同时合成路数，建议保持 1（名额只有 1） |
| `mimo.retry_attempts` | `0` | 仅对 429 / 5xx / 网络错误重试；超时不属于可重试错误 |
| `mimo.retry_backoff_seconds` | `1.5` | 重试退避基数，按 2 的幂增长 |
| `mimo.connect_timeout` | `10.0` | 建连超时（秒），与整体超时分开 |
| `mimo.allow_private_base_url` | `false` | 允许把音频发往内网/本机地址（只有自建代理时才需要） |
| `voice.reference_path` | `reference.wav` | 仅 `preset = 自定义` 时生效，填 `references/` 下的文件名 |
| `voice.reference_strategy` | `single_file` | 需要 ffmpeg 的策略：`best_single` / `balanced` / `full_merge` |
| `voice.auto_prepare_reference` | `true` | 参考 WAV 超过 5 秒或静音偏多时，自动按句拼接成 3–5 秒并缓存 |
| `trigger.decision_ttl` | `10.0` | 判定有效期（秒） |
| `trigger.overflow_policy` | 保留文字 | 超长时：保留文字（不合成） / 截断（截到上限再合成）；旧写法 `text` / `truncate` 仍兼容 |
| `trigger.english_policy` | 只删口癖 | 原样念 / 只删口癖（默认，删 `ww`、`emmm` 这类）/ 全部删除（删所有拉丁串，会误伤 `LLM` 等真词）；旧写法 `keep` / `strip_tics` / `strip` 仍兼容 |
| `trigger.random_requires_chinese` | `true` | 随机路径遇英文改发文字 |
| `trigger.mention_priority` | `true` | 被 @ / 点名后抬高下一条回复的语音概率 |
| `trigger.mention_probability` | `0.6` | 点名那一次的语音概率，与 `probability` 取较大值 |
| `trigger.mention_ttl_seconds` | `90.0` | 点名优先的有效期（秒），用掉即清 |
| `trigger.emotion_weighting` | `true` | 按情绪标记给抽签加分 |
| `trigger.emotion_step` / `emotion_cap` | `0.04` / `0.2` | 每项加分与总上限 |
| `delivery.trim_tail_silence_ms` | `250` | 尾部静音超过这个毫秒数就裁掉（只留 150ms），0 = 不裁 |
| `delivery.tail_pad_ms` | `120` | 处理完后补多少毫秒尾静音，避免播放端吃掉最后一个字 |
| `delivery.peak_normalize` | `true` | 峰值统一拉到 −1.5 dBFS；单条最多提 +6 dB 并软限幅，避免放大破音 |
| `commands.enabled` | `true` | 是否响应 `/voice`、`/vc` 命令 |
| `commands.admins` | `[]` | 允许使用命令的账号（QQ 号或 `qq:ID`），可填多个；留空谁都不能用 |
| `commands.test_max_chars` | `200` | `test` / `say` 单次最多朗读多少字，超过直接拒绝 |
| `triggers.enabled` | `true` | 是否启用触发词（私聊直接生效，群聊需 @ 或点名） |
| `triggers.rules` | 一条：`用语音` / `任意` | 触发词规则：`word` + `mode`（任意 / 头 / 尾） |
| `delivery.text_first` | `true` | 并存时文字先发还是语音先发 |
| `api.enabled` | `true` | 是否开放 `voice_say` 给其他插件 |
| `api.auth_enabled` | `true` | 口令校验开关：开 = 必须带对访问口令；关 = 不校验（任何插件都能调用，慎用） |
| `api.token` | 空 | 访问口令；留空自动生成并存入 `api-token.txt`（重启沿用），私聊 `/voice status` 查看 |
| `api.rate_limit_seconds` | `5.0` | 全局调用间隔（秒），0 = 不限 |
| `scheduled.enabled` | `false` | 是否启用内建定时语音 |
| `scheduled.entries` | `[]` | 定时条目（time / days / target / text / content，最多 20 条） |
| `filters.group_mode` | 全部 | 群聊放行：全部 / 白名单 / 黑名单（旧写法 `all` / `whitelist` / `blacklist` 仍兼容） |
| `filters.private_mode` | 全部 | 私聊放行：全部 / 白名单 / 黑名单（旧写法同上） |
| `filters.group_ids` | `[]` | 群号列表 |
| `filters.private_user_ids` | `[]` | 私聊对方 QQ 号列表 |

旧版本的残留键会被自动忽略（`extra="ignore"`），升级时不需要手工清理 `config.toml`。

## 线上表现

参考与超时策略几经调整，维护与发版口径见 [`docs/MAINTAINING.md`](docs/MAINTAINING.md)（按天的完整观测数据在维护者的本地工作区文档里，不随插件发布）。当前状态（2026-11-07）：

- 语音占 bot 消息的比例：默认抽签 15% 时约 **13–14%**；开启点名 / 情绪加权后约 **20–27%**（健康时段实测 21.0%、27 条/132 条）。
- 触发来源（11-05 → 11-07 共 73 条）：`random` 39 / `mention` 21 / `emotion` 13（12 条「感叹」+ 1 条「拟声」）；情绪判定原先跑在清洗之后，「问句 / 波浪号 / 省略号 / emoji」四类永远命不中，11-07 已改为看原始回复。
- 失败全部是上游超时，失败时回退文字；**429 = 0**（见「429 与超时」）。
- 克隆距离（输出与参考的频谱距离，越低越像）：内置理塘王中位 3.39 dB，可爱少女 7.66–8.57 dB（素材本身的声线离 MiMo 更远，四套参考里最不稳定的一档）。

## 目录结构

```
<插件目录>/
├── plugin.py                    # 入口：生命周期 / Hook / 过滤 / 合成编排
├── core/                        # 可复用的纯逻辑
│   ├── constants.py             # 阈值与默认值
│   ├── config.py                # 配置模型 + api_base_url 校验
│   ├── text.py                  # 朗读清洗 / 英文口癖策略
│   ├── audio.py                 # WAV 读写 / 频谱曲线 / 音色对齐 / 参考瘦身
│   ├── trigger.py               # 点名窗口 / 情绪加分
│   ├── triggers.py              # 触发词：词 + 位置（任意/头/尾）匹配与归一化
│   ├── timeout.py               # 失败归类
│   ├── schedule.py              # 定时表的时间 / 星期解析
│   ├── commands.py              # /voice 解析与回执文案
│   ├── song_library.py          # 曲库：songs.json 读写 / 匹配 / 别名与标签
│   ├── song_intent.py           # 点歌意图：正则编译 / @ 与点名判断 / 候选提示
│   ├── song_media.py            # 音频探测（mp3 / wav / flac 时长）与 wav 降采样
│   ├── atomic.py                # 原子写：唯一临时文件 + os.replace + 重试
│   └── pending.py               # 临时池：入站音频旁路落盘、认领与过期清理
├── tests/                       # 731 条断言，不依赖 pytest
├── config.example.toml
├── _manifest.json
├── assets/icon.svg              # 商店图标
├── samples/                     # 商店页试听样音（理塘王 / 可爱少女，约 3.8 s）
├── tools/                       # render_sample.py / build_reference.sh / run_checks.ps1
├── .github/workflows/ci.yml     # 每次 push 跑 ruff / mypy / 单测
├── presets/                     # 四套内置参考（随插件发布）
│   ├── reference-bingtang.wav
│   ├── reference-jasmine.wav
│   ├── reference-keai.wav
│   └── reference-litang.wav
└── docs/MAINTAINING.md
```

数据目录一般位于 `data/plugins/<插件 id>/`，启动日志会打印一行 `参考音频目录：...`。
`voice.reference_path` 只写文件名，插件会先找数据目录，再回退插件根目录（兼容旧版布局）。

## FAQ

**为什么这条回复没出语音？** 走随机路径（默认「随机+模型」也是随机抽签）时要同时满足四条：

1. `trigger.probability` 抽中（默认 15%）；
2. 文本不超过 `trigger.short_reply_max_chars`（默认 60 字）；
3. 文本里没有 2 个以上连续英文（`trigger.random_requires_chinese`）；
4. 该群 / 私聊在 `filters` 放行名单里。

模型主动请求（「随机+模型」下的 `mimo_voice_say`）只跳过第 2 条，其余仍生效。

**明明抽中了，收到的却是文字？** 合成超时（25 秒）、上游 5xx、返回静音或音频异常都会回退文字，日志里有一行 `语音合成失败（...），回退文字`。

**为什么不等久一点、或者失败了再试一次？** 账号并发名额只有 1，超时那条在服务端还占着名额，再发也是一次 429（详见「429 与超时」）。

**听起来不像参考音频？** 参考换成 1–5 秒、安静环境、单人、无背景音乐的干声；`voice.auto_prepare_reference`（默认开）会把过长的参考自动切句拼到 3–5 秒并做响度归一。`delivery.timbre_match` 能补一部分频谱差，但补不了混响和削顶失真。

## 已知限制

- QQ 不支持「引用 + 语音」组合，转语音时会去掉引用段。
- `random_requires_chinese` 只约束随机路径；模型主动请求的语音如果文本里有英文，仍会被逐字母念出来（此时可把 `english_policy` 设为「全部删除」，代价是 `token`、`cos` 这类词也会被删）。
- `strip_tics` 的口癖白名单基于「整词重复辅音 / 元音 + 重复辅音≥3」的启发式，`yyds`、`awsl`、`nb` 这类网络缩写不会被删。
- 上游延迟抖动大（不同时段 p50 3–5 秒、p95 8–48 秒），单次超时定在 25 秒：更长的等待只会牺牲吞吐，长尾那 6% 主动放弃。
- 单路并发是有意为之：3 路并发会让单路延迟翻十倍。

## 隐私

参考音频只保存在本地（插件目录，或数据目录下的 `references/`）；参考瘦身结果与 ffmpeg 参考策略的处理结果缓存在 runtime 目录的 `reference-cache/`（拿不到时退回插件目录）。

除了随请求发给你配置的 TTS 服务（当前实现为小米 MiMo 官方 API：待合成文本与参考音频会发往 `api.xiaomimimo.com`）外，不会上传到任何地方。`mimo.api_base_url` 决定请求发往哪里，请只填写可信地址。

## 关于 ffmpeg（可选依赖）

内置音色与默认的 `voice.reference_strategy = "single_file"` 都**不调用任何外部命令**，大多数用户不需要装 ffmpeg。

只有选了 `自定义` 又把 `reference_strategy` 改成 `best_single` / `balanced` / `full_merge` 时，才会用宿主机的 `ffmpeg` 对**你自己提供的参考音频**做裁静音 / 截段 / 合并 / 重采样：

- 调用方式是固定参数列表（`subprocess.run([...], check=True)`），不经 shell、不做字符串拼接，也没有任何聊天内容或用户输入拼进命令行；
- 输入只有 `references/`（或插件根目录）下的音频文件和你配置的数值；
- 不联网、不下载任何东西，只在本机做转码；
- 结果缓存在 runtime 目录的 `reference-cache/`，同一份参考只处理一次。

宿主机没有 `ffmpeg` 时，插件会在加载时退回 `single_file`，不会报错。

## 更新日志

### 0.8.1

- **入库时告警「时长探测失败」**：mp3/wav/flac 的时长读不出来（文件损坏、非标准编码、只有 header）时，`/voice sing add` 仍会入库，但回执会显示「时长未知」并附一句告警，日志也记一条 warning——不再静默按 0:00 处理。
- **商店页试听样音**：理塘王「这是麦麦的语音回复，用的是理塘王音色，来听听效果。」（约 6 秒）/ 可爱少女「你好，我是可爱少女。这是 MiMo 语音回复的预设音色。」（约 3.7 秒）；README 与插件市场详情页可直接播放，生成脚本 `tools/render_sample.py` 随仓库发布。
- 测试 664 → 670 条。

### 0.8.0

- **API 口令默认化**：`api.token` 留空不再等于「不校验」，而是自动生成一个 32 字符随机口令并写入插件数据目录 `api-token.txt`，重启沿用、不轮换；`/voice status`（仅管理员私聊）明文显示当前口令。新增 `api.auth_enabled` 开关（默认开），关掉时完全关闭校验并在日志里告警一次。**不兼容变更**：依赖「留空即免口令」的调用方升级后需要带上前缀口令，或把 `api.auth_enabled` 关掉。
- **配置页全面汉化**：12 个小节的所有字段都补了 `json_schema_extra.label`（此前回退显示英文字段名），定时条目、触发词规则这类列表项的子字段也一并补上；新增单测扫描 schema，以后加字段漏写中文标签会直接失败。
- 配置项的下拉选项值全部改成中文（触发模式、超长处理、英文策略、放行方式、内容类型）；旧英文值在加载时自动换算，老 `config.toml` 不用手改，新保存的配置会写成中文值。
- 随机点歌的默认正则补上「唱」：`(?:随机|随便|任意)(?:唱|来|放)?(?:一)?(?:首|个)`，「随机唱一首」也能命中（`songs.random_patterns` 可自行覆盖）。
- 测试从 636 条增至 670 条；`config.example.toml` 新增 `api.auth_enabled`（模型字段 76 → 77 项）。

### 0.7.0

- **唱歌点播**（`[songs]`，默认关）：管理员发音频后 `/voice sing add <歌名>` 入库；所有人 `/voice sing list` 看清单、`/voice sing <歌名/别名/标签>` 点播、`random` 随机一首（避开最近 3 首）。管理员还能 `/voice sing send <目标> <歌名>` 把歌直接发到指定群/QQ。最多 50 首、单首 5 分钟、单文件 20 MB，mp3/wav/flac 直发。另有意图层：群里被 @ 后说「唱一首雨爱」或「随机来一首」，插件把候选/随机提示交给模型，模型调用 `mimo_voice_play_song` / `mimo_voice_play_random` 就直接发语音条。
- **旁路收集**：入站音频走观察钩子落盘到 `pending/`，不拦截、不改写原文，其他插件照旧可用；1 小时过期、总量 300 MB 上限。
- **维护命令**：`set name/alias/tags`（全量替换）、`addforce`、`del`（只认歌名）；歌名与别名库内唯一；入库与维护跟 `test`/`say` 一样**只限私聊管理员**。
- `/voice sing` 在群聊里也能用（其余命令仍是仅私聊、仅管理员）；新增纯标准库音频探测，不依赖 ffmpeg。

### 0.6.0

- **语音 + 文字并存**（`delivery.keep_text`，默认关）：打开后回复拆成两条消息——文字（模型原文）+ 语音（`text_first = false` 可反序）；文字等语音就绪才发，合成失败只发文字。
- **内建定时语音**（`[scheduled]`，默认关）：到点主动往指定群 / QQ 发一条固定文本语音；`content` 预留了「模型现写」的位置。
- **对外 API `voice_say`**：给 `stream_id` 就发送、不给只返回 base64；`api.token` 是可选共享口令（宿主不传调用方身份），并加全局调用间隔与长度上限。
- 单测接入 CI：`.github/workflows/ci.yml` 在每次 push / PR 上跑 ruff、mypy 与 369 条断言。
- 修复：自己发出的文字不再被当成模型回复转成语音（此前开 `keep_text` 时一条回复可能连出 2–3 条语音）；`/voice test`、`/voice say` 开 `keep_text` 时也带文字。

### 0.5.6

- **触发词**：群里 @ 机器人（或私聊）后，文本里出现触发词就让这条回复改用语音。规则只填「词 + 位置（任意 / 头 / 尾）」，按字面匹配、不写正则；不剥词、不改消息，失败照常回退文字。
- 触发窗口 = `general.timeout + 10` 秒；同会话 5 秒内只记一次；命令消息不参与。
- `/voice status` 新增触发词一段（是否启用、窗口、已配置条目），并补上失败类型分布（如 `429×2`）。
- `/voice say` 不再限制目标白名单（`commands.say_targets` 已移除）：能进管理员列表的人就是可信的。
- `commands.admins` 启动时会校验，写成昵称或带空格的条目会告警并跳过。

### 0.5.5

- **手动命令层**：`/voice`（或 `/vc`）新增 `on` / `off` / `test` / `status` / `say` / `help`，全部仅私聊、仅管理员（`commands.admins` 可配多人，支持 `qq:ID` 写法）。`say` 可把语音发到指定群或 QQ，目标解析按「活跃会话 → 新建会话」依次尝试。
- **点名 / 情绪加权验收**：情绪判定已改用清洗前的原始回复；本轮补上来源分布的全量统计口径（不再用临时脚本估）。
- **参考体检与迁移提示**：旧布局（音色文件在插件根目录）仍兼容，但启动时会提示一次建议迁到 `presets/`。
- 新增 `tools/config_compat.py`，可检查/修复「命令配置写错段落」的旧配置。

### 0.5.4

- **一条语音只发一次请求，超时固定 25 秒**：删除 p80 自适应超时（`timeout_mode`）与超时补发（`retry_on_timeout`）。依据是 11-06 的名额实验：账号级 TTS 并发名额只有 1，超时后服务端仍在生成（最长 72.7 秒），补发必 429。
- **点名优先 + 情绪加权**（0.5.6 起默认开）：被 @ / 点名后下一条回复按 0.6 概率出声；带感叹号、叠字、表情的回复按项加概率（+0.04/项，上限 +0.2），判定看清洗前的原始回复。
- **埋点补字数与音频时长**：成功行变成 `语音合成耗时：3.42s（timeout 25.0s，第 1 次，12 字，音频 3.33s）`，失败行补 `，12 字`。
- **内置「可爱少女」参考换成原样 8.41 秒版**：A/B/C 实测原样版离群值最少（两句拼接版中位 7.10、最大 12.49 dB；单句中位 8.66），代价是每次多传约 220 KB。

更早的 0.5.0–0.5.3 改动、以及每个版本的数字依据，见 [CHANGELOG.md](CHANGELOG.md)。

## 开发

```bash
# 语法与配置校验
python -m py_compile plugin.py core/*.py
python -c "import tomllib; tomllib.load(open('config.example.toml','rb'))"

# 静态检查 + 类型检查 + 单测（依赖见 requirements-dev.txt）
pip install -r requirements-dev.txt
ruff check .
mypy plugin.py core tests tools   # 需先装 maibot-plugin-sdk，否则基类被当作 Any，会漏掉 self.config 的类型问题
python tests/run_all.py     # 十六组共 731 条断言（文本/音频/配置/超时/触发/命令/触发词/定时/并存/API/点播/曲库/探测/意图层/回归）
```

Windows 上等价的一条命令：`pwsh -File tools/run_checks.ps1`（已处理控制台编码与临时目录的差异）。

CI（`.github/workflows/ci.yml`）在每次 push / PR 上跑同样三条命令。测试不依赖 pytest，只用标准库，容器里 `/MaiMBot/.venv/bin/python tests/run_all.py` 也能直接跑。

部署到运行中的麦麦（示例：NAS 上的容器）：

```bash
tar czf /tmp/mv.tgz --exclude='*/__pycache__' plugin.py core presets assets tools \
    config.example.toml _manifest.json README.md CHANGELOG.md LICENSE
cat /tmp/mv.tgz | ssh user@nas 'mkdir -p /tmp/mvnew && tar xzf - -C /tmp/mvnew && cp -a /tmp/mvnew/. <插件目录>/'
```

Windows 自带的 `scp` 走 SFTP 协议，对着绿联 NAS 常报 `dest open ... No such file or directory`；改用上面的 `cat | ssh` 管道（或给 `scp` 加 `-O` 走旧协议）。目标目录若不是运行用户所有，`cp -a` 会保留属主，`__pycache__` 里的旧 `.pyc` 报 Permission denied 无碍——源码照常覆盖。

插件目录里的文件被改动后，麦麦的文件监视会自动重载扩展插件；`plugin.py` 的语法错误会让**所有**扩展插件一起停摆，改完务必先本地 `py_compile`。

仓库里只提交四套内置音色（`presets/reference-{bingtang,jasmine,keai,litang}.wav`，白名单放行）；
你自己的参考音频和 `references/`、`voices/` 都已被 `.gitignore` 排除，不会被误提交。

回滚：`git checkout <上个版本> -- plugin.py` 后重新铺文件即可；配置项只增不减，旧配置一般无需改。

## License

MIT。上游 `ling-tts-bot` 版权所有 (c) 2026 Ling-LA，本项目保留其许可声明。
