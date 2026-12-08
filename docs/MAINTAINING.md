# 维护手记

> 写给以后还想继续把它做得更好的自己。商店最新可装 **0.6.0**（11-18 13:16 发版，tag/Release `6606dce`，Release id `449554364`；11-19 00:39 自动收录，审核单 [#1724](https://github.com/Mai-with-u/plugin-repo/issues/1724)，`decision=pass`、`risks=[]`）；上一版 0.5.6 = `accced2`（11-11 07:13 收录 [#1584](https://github.com/Mai-with-u/plugin-repo/issues/1584)）、0.5.5 = `f519fa0`（11-10 01:33 收录 #1544）、0.5.4 = `0ab88e2`（11-08 05:46 收录 #1496）。
>
> **0.8.2 状态（2026-12-08 22:37 已发版）**：tag `v0.8.2` → `5a41558`、Release id `473868388`；只重录 `samples/` 两段试听样音（理塘王约 6.0 s、可爱少女约 3.7 s）并改 README 音频地址到 `v0.8.2`；代码与配置零改动。
> **0.8.1 状态（2026-12-08 15:19 已发版）**：tag `v0.8.1` → `14d8311`、Release id `473364167`；内容：时长探测失败时入库回执告警（仍入库）+ 商店页试听样音（`samples/sample-litang.mp3`、`sample-keai.mp3`，README 内嵌 `<audio>`）；NAS 与 tag 一致（`plugin.py` sha256 `b33273b2…`）；15 文件 670 断言全绿。
> **0.8.0 状态（2026-12-08 00:14 已发版）**：tag `v0.8.0` → `e42efd4`、Release id `472563171`（非草稿非预发布，body 取 CHANGELOG 段 + 安装/不兼容提示）；NAS 与 tag 一致（`plugin.py` sha256 `e5d4f5c4…`）；商店收录等 plugin-repo cron（北京 15:00 / 02:00）。`api.token` 留空改为自动生成 32 字符随机口令并写入插件数据目录 `api-token.txt`（重启沿用、不轮换；换口令 = 删文件后重启），新增 `api.auth_enabled` 口令校验开关（默认开；关掉时完全不校验、启动告警一次；开发期的 `auth_mode` 写法仍兼容），`/voice status` 仅管理员私聊明文显示口令；配置页 12 段 77 字段与 `[[scheduled.entries]]` / `[[triggers.rules]]` 子字段全部中文 label，**所有下拉选项值也全中文**（触发模式 / 超长处理 / 英文策略 / 放行方式 / 内容类型；旧英文值由 `field_validator(mode="before")` 换算）；关键字段说明重写；随机点歌默认正则补「唱」；15 文件 664 断言全绿。
> **0.7.0 状态（2026-12-04 已发版）**：tag `v0.7.0` → `1ae3e75`、Release id `468898286`（12-04 16:52，`target_commitish` 对齐同一提交）；唱歌点播 + 意图层 + 定向/随机发歌 + P0/P1/P2 加固已写完并在 NAS 私聊/群聊真机验证，15 个文件 636 条断言全绿（0.8.0 起 660）；NAS 插件目录已铺开发版（`plugin.py` sha256 与本地一致），线上 `[songs] enabled=true`、曲库 3 首，`config.toml` 已按 0.7.0 新键重写（旧 `trigger_words` 删除，补 `max_total_mb` / `lookup_file_url` / `intent_patterns` / `intent_names` / `require_mention`）。**12-04 用户验收后打 tag 并发 Release**；商店收录等 plugin-repo cron。
>
> 0.6.0 内容：语音 + 文字并存（`delivery.keep_text`，默认关）、内建定时语音（`[scheduled]`，默认关）、对外 API `voice_say`（`api.token` 共享口令 + 全局限流）、单测接入 CI；设计见 `docs/superpowers/specs/2026-11-11-voice-0.6.0-design.md`，计划见 `docs/superpowers/plans/2026-11-11-voice-0.6.0.md`；11 个文件 369 条断言全绿。11-16/11-17 两处线上修正：并存改成文字、语音各一条（混合数组部分适配器只落地语音段）；插件自己发出的文字按 `(会话, 文本)` 记 10 秒标记、不再被转成语音（此前 `keep_text` 会连出 2–3 条语音、`/voice say` 回执也会被读出来），`/voice test|say` 开 `keep_text` 时也带文字。
>
> 已确认的上游限制：MiMo 每个账号的 TTS 并发名额只有 1，客户端超时后服务端仍在生成（探针最长 72.7 秒），超时后重发必 429（0.3–0.5 秒内被拒）。所以「重发」「自适应等更久」都不再有意义，见 cross-repo `docs/analysis-dual-draft.md` 与 README 的「429 与超时」。
>
> NAS：0.7.0 运行时（`plugin.py` sha256 `fd9cd876…`）已于 2026-11-20 部署并复核一致，12-07 再次核对文档与仓库一致；商店 12-04 17:51 收录 0.7.0（[#1945](https://github.com/Mai-with-u/plugin-repo/issues/1945)）。0.6.x 计划做纯 Python 参考烘焙 + 内置音色扩充（`voice.pitch` 三档在 10-31 实测全部失败，已不做）；熔断仍未做，等失败簇数据。

## 1. 这是什么，在哪

| 项 | 值 |
|---|---|
| 插件 | MiMo TTS 语音回复（把麦麦的纯文本回复按比例替换成语音条） |
| 插件 id | `github.SoulString-Dev.maibot-mimo-voice` |
| 仓库 | https://github.com/SoulString-Dev/maibot-mimo-voice |
| 上游 | fork 自 `Ling-LA/ling-tts-bot`（MIT，保留版权声明） |
| 部署形态 | 放进麦麦插件目录；自定义参考音频放插件**数据目录**的 `references/` |

运行形态：hook `send_service.before_send` 把出站纯文本改写成 `voice` 段。**不需要**适配器私有 API；manifest 只声明真正用到的 6 项能力（`send.text`、`send.hybrid`、`chat.get_stream_by_group_id`、`chat.get_stream_by_user_id`、`chat.open_session`、`api.call`；最后一项只用于给 QQ 文件消息补一次下载地址，用途见下文审核口径），多声明一项就多一份审核风险。

## 2. 发版流程

**`CHANGELOG.md` 是版本变更的唯一事实源**：先改 CHANGELOG，再把对应段落拷进 Release 说明；README 只保留最新一版的要点。

```bash
git add -A && git commit -m "feat: ..." && git push origin main
git tag -a vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z   # 版本号必须与 _manifest.json 完全一致
# 再建 GitHub Release（body：改动 + 实测数据 + 安装/依赖 + License 署名）
```

发完**不用**手动提商店申请：索引 cron（UTC `0 7,18`，北京 15:00 / 02:00）会自动发现新 Release → 建 `[Release]` issue → 打 `validated` → 机器审核；零风险自动写进 `plugin_versions.json`。
- Windows 上别用 scoop 装的 niugit：`git push` 会报 `schannel: AcquireCredentialsHandle failed: SEC_E_NO_CREDENTIALS`，改用 `"C:/Program Files/Git/cmd/git.exe" -c credential.helper= …`（origin URL 内嵌 token）。

### 发版铁律

- **tag 一经收录不可变**，要改内容只能发新版本号。
- **`sdk.max_version` 第一、二位不能写 99**（现规范 `2.12.0–2.12.99`；`host_application: 1.3.0–1.3.99`）。
- 同期多个 Release 会并成一批（每批最多 5 个，多余 `discarded` 不补审）。
- 版本号在 `plugin.py` 的 `config_version`、`config.example.toml`、`_manifest.json` 三处，必须一起改；只改构建脚本/文档时 `config_version` 可不动。

## 3. 商店审核在查什么

自动审核（`codex-mai-review`，每单 8 次额度），会把 `plugin.py` 逐行读完并与已收录基线做全量 diff。明确检查：

1. 文件读写只落 `ctx.paths.data_dir` / `runtime_dir`；拒绝对路径与 `..`；不能有删除类调用。
2. 只向用户配置的 `api_base_url` 发必要数据；不上传用户/群/聊天；无遥测、不下载执行远程代码。
3. `api_key` 只进请求头、不进日志；错误响应体截断。
4. 不读数据库、不改宿主配置，全走 SDK 面。
5. `subprocess` 只允许固定参数、不经 shell、聊天内容不进命令行（默认路径最好完全不调用）。
6. manifest 与实现一致：`capabilities` 要真（0.7.0 起 6 项，`api.call` 的用途要能解释清楚）、`plugin_type` 合法、依赖要声明。
7. 只用宿主注册过的 hook 点；SDK 符号按 PyPI 源码逐条比对。
8. 无 `eval/exec/pickle/shell=True`。

### 0.8.0 新增项的审核口径

- `api.auth_enabled = false`（旧写法 `auth_mode = "off"` / 「关闭」）是显式降低安全性：默认开，只有用户主动关掉才完全不校验，启动时告警一次；README 「对外 API」一节写明宿主调用不传调用方身份、关掉后无法区分调用方。
- 自动口令不写回 `config.toml`（避免配置热更新循环），存在插件数据目录 `api-token.txt`，只在 `/voice status`（管理员私聊）显示、日志不打印。
- 配置页 label 只是展示文案，不改变字段名与 TOML 键；新增单测覆盖全部 77 个字段，审核时可直接看测试断言。
- 字段说明（`description`）保持中文长句；`label` 是短名，两处都改会不一致，改动时以 `label` 为准。

### 0.7.0 新增能力的审核口径（审查前对照）

- **`api.call` 为什么需要**：适配器把 QQ 文件消息转成文本时只给 `[文件] 名字，大小: N`，没有下载地址；插件声明 `api.call`，只在用户主动 `/voice sing add` 且本会话刚发过音频时，调 `message.get_*_msg_history` 找 `file_id`、再调 `file.get_*_file_url` 换一次地址。参数固定、不遍历历史、不读聊天以外的信息；`songs.enabled=false`（默认）时一次都不调用。README 有同文说明可直接贴审核。
- **删除类调用**：只删插件自己写的数据——`pending/` 里的过期音频、`songs/.trash/` 里超过 7 天的文件、`del` 明确要求删掉的曲库文件；路径全部拼在 `ctx.paths.data_dir` 下，条目来自 `songs.json` 时还会拒绝带 `/`、`\`、`..` 的名字。
- **下载**：只在入库链路里下载 QQ 文件（语音条走 base64，不需要网络）；只接受 http(s)、公网地址，解析结果与每一跳跳转都重新校验，文本来源的链接只认 QQ 域名；大小受 `songs.max_file_mb`（默认 20 MB）限制。不下载执行、不传用户/群 ID 到第三方。

### 历史被挑出的问题（当 checklist）

| 类型 | 问题 |
|---|---|
| 致命 | `random.random()` 忘记 `import random`，默认模式下必抛 `NameError`，而 handler 是 SKIP → 静默失效 |
| 性能 | hook `timeout_ms=300000` 过长；`subprocess.run` 阻塞事件循环（改 `asyncio.to_thread`） |
| 路径 | `.cache` 写进插件目录（改 `ctx.paths.runtime_dir`）；`.gitignore` 漏 `voices/` |
| API | `parameters_schema` 无效，应写 `parameters`；`activation_type` 是 `@Action` 时代遗留字段 |
| 转义 | ffmpeg concat 的 `file '<path>'` 未转义单引号 |
| 逻辑 | 往 `kwargs["messages"]` 注入提示是死代码（planner hook 没这个键） |
| 泄漏 | 错误体前 400 字符进 warning（改 120 字符 + 折叠空白） |
| 隐私 | 示例里出现真实群号 / QQ（全部换占位） |

## 4. 运行时坑（比审核更值得记）

- **一个坏插件会拖垮整个扩展插件 runner**（曾漏调 `super().__init__()` → 7 个第三方插件停摆）。改完至少 `py_compile` 再重启。
- **热重载重置实例状态**：`on_config_update` 要清 `_reference_uri`、`_reference_stamp`、`_timbre_target_cache` 等缓存；正在合成的那一条会失败（降级文字）。
- SDK 的 `config` / `ctx` 是只读 property；测试里用 `inst.__dict__["_plugin_config_instance"]`、`inst.__dict__["_ctx"]`。
- `PluginConfigBase` 是 `extra="ignore"`：删配置键不会让旧 `config.toml` 报错，宿主会按新 schema 重写。
- TOML 不能重复声明同一张表，分组只能用注释。
- hook 可用键：`send_service.before_send`（可改 message / abort）、`send_service.after_send`（`message_id` 已是平台回执）、`maisaka.planner.before_request`（只有 `items`/`tool_definitions`/`session_id`，不能 abort）。
- **静态检查要装在带 SDK 的环境里跑**：没有 `maibot-plugin-sdk` 时基类会被当成 `Any`，`self.config.xxx` 的字段错误一个都发现不了（CI 第一次跑就因此红过一次）。本地先 `pip install --user "maibot-plugin-sdk>=2.12"` 再跑 `mypy plugin.py core`。
- 出站消息里 `user_info.user_id` 是**机器人自己**；要拿对方 QQ 得在 `chat.receive.before_process` 记 `session_id → 用户`。

## 5. 部署与验证

```bash
tar czf /tmp/mv.tgz plugin.py core presets config.example.toml README.md _manifest.json   # presets/ 从 0.5.3 起必带
scp -O -P <ssh端口> /tmp/mv.tgz user@<nas>:/tmp/   # 没有 scp 时：cat /tmp/mv.tgz | ssh … 'cat > /tmp/mv.tgz'
ssh -p <ssh端口> user@<nas> "cd <部署目录> && tar xzf /tmp/mv.tgz && find . -name __pycache__ -type d -exec rm -rf {} + && sudo chown -R 1000:1000 ."
```

- 文件监视会自动热重载；整套重启用 `sudo docker restart maim-bot-core`。
- 成功标志：`MiMo 语音插件已加载：音色=…, mode=…, probability=…, 英文=…, 音色对齐=…`、`参考音频目录：…`、扩展插件 `已加载=N，失败=0`。

## 6. 音色工程（数值都是实测出来的）

- 语速/音高**不在配置里**，烘焙在参考音频里（`tools/build_reference.sh` 的 `PITCH TEMPO TRIM`）；改了要重新生成参考。
- 稳定音色的关键不是低 `temperature`，而是 user 角色的风格指令：同文本 5 次 f0 离散度 σ 34.6Hz → 5.5–13.6Hz。现行文案见 `DEFAULT_STYLE_INSTRUCTION`；早期"语速平稳"会把语速拖慢 20% 以上，别再用。
- 参考音频：单句 2–5 秒、24kHz 单声道 16-bit WAV、无静音头尾、无 BGM/混响。
- `timbre_match`（0.4.0 起默认开）按参考的相对频谱做 ±6dB 补偿；脏参考/带混响收益小，很暗的参考会反向压暗。
- 克隆只传递"大致身份"，不传递细节音色；拿克隆输出再当参考（自举）无效。

## 7. 指标口径（看线上表现时别踩）

- DB 表 `mai_messages`；`raw_content` 是 **msgpack**（`msgpack.unpackb(raw, raw=False)`），语音段是 `{"type":"voice"}`。统计 bot 发言要用 `user_id`，**不要用 `account_id`**（入站消息也算在它头上）。
- 日志 `app_*.log.jsonl`，字段是 `event`；timestamp 有两种格式；同一事件会出现在多个轮转文件里 → **按秒去重**。
- 比例失真两个来源：`trigger.decision_ttl` 复用抽签；随机路径会跳过含拉丁字母的文本（分母应取"候选池"）。

## 8. 备份与回滚

- 宿主每次改配置都会留 `config.toml.bak-*`；升级 `plugin.py` 前留 `plugin.py.bak-<stamp>`。
- 回滚：`git checkout <tag>` 取文件 → 重新打包覆盖 → 热重载。
- 紧急关闭：`config.toml` 里 `[plugin] enabled = false`（热重载即生效）。

## 9. 后续打算继续优化的方向

1. **纯 Python 参考音频加工**（彻底去 ffmpeg）：重采样/变调/裁静音/淡入淡出/响度归一，上传即生成多档音高供下拉。0.5.2 的 `prepare_reference` 已覆盖"切句 + 拼接 + 响度归一"，0.6.0 只差重采样与 WSOLA 变调。
2. **超时策略已收敛（0.5.4）**：一条语音一次请求、固定 25 秒、失败即回退文字。p80 自适应（0.5.3）与超时补发都在 11-06 删除——MiMo 每账号 TTS 并发名额只有 1，重发必撞 429（见 cross-repo `docs/analysis-dual-draft.md`）。熔断仍未做，等失败簇数据。
3. **继续拆分**：`plugin.py` 已经把文案/配置/音频/触发词/命令/定时拆进 `core/`（`plugin.py` 仍有约 2100 行）；下一步是把 TTS 请求与参考音频管理也搬出去，仍作为"只拆分不带功能改动"的补丁版本。
4. 产品侧：商店页放样音、英文 README。
5. 已评估**不做**：本地音频缓存、RVC/翻唱（无 GPU）、用提示词管英文（实测无效且会改坏内容）、**双候选自动选优**（8 个客观指标与人工标注重叠，选一≈抛硬币，见 cross-repo `docs/roadmap.md` §5.6 / 项目总览 §3.2）。

## 10. 过一段时间维护时，先确认这三件事

1. 商店有没有新审核 issue 与 `plugin_versions.json` 里的最新可装版本。
2. MiMo API 形态是否变了（模型名、`audio.voice` 传 data URI、`modalities:["audio"]`）——变了整条链路要重测。
3. 麦麦宿主升级后：hook 点是否还在、`ctx.paths` 语义、SDK 符号重命名（`sdk.max_version` 同步上调）。

## 附：常用命令

```bash
docker exec maim-bot-core /MaiMBot/.venv/bin/python -m py_compile /MaiMBot/plugins/maibot-mimo-voice/plugin.py /MaiMBot/plugins/maibot-mimo-voice/core/*.py
docker logs maim-bot-core 2>&1 | grep -E "maibot-mimo-voice|扩展插件" | tail -20
docker exec maim-bot-core sh -c 'grep -h "替换为语音" /MaiMBot/logs/app_*.log.jsonl | tail -5'
```
