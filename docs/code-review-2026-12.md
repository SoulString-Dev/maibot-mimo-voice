# 代码审查与重构记录（2026-12）

> 分支：`refactor/code-quality-20261210`  
> 范围：`maibot-mimo-voice` 全仓库（`plugin.py`、`core/`、`tests/`、`tools/`、CI 与文档）  
> 原则：先修正确性/安全，再做行为保持型性能与可维护性改造；不为“看起来整洁”做高风险大拆分。

## 1. 基线

| 项目 | 审查前 |
|---|---|
| 单测 | 15 个文件 670 条断言全绿 |
| `ruff check .` | 通过 |
| `mypy plugin.py core` | 通过 |
| `mypy tests tools` | 15 个错误 |
| `plugin.py` | 3655 行，约 166 个函数/方法 |
| CI | Python 3.13，SDK `>=2.12`（实际装到 2.22.1），mypy 只查源码 |

## 2. 已修复（P0/P1）

### 正确性

- **点歌精确匹配**：`play_song` / `play_random` / `/voice sing` 统一 `best_matches`（精确名 → 别名 → 包含），不再把「晴天」随机发成「晴天娃娃」。
- **共享音频误删**：入库文件名改为 `sha 前缀 + 随机后缀`；替换/删除只清理无人引用的文件；入库失败删除新文件；替换后旧文件回收站 mtime 刷新。
- **`/voice off` 绕过**：`play_song` 改走 `_deliver_song`，遵守会话开关、`max_file_mb`，并记录最近播放。
- **合成失败回退**：失败路径也消费一次性语音许可与触发词窗口，下一条无关消息不会被转语音。
- **时长显示**：`Song.label()` 先四舍五入总秒数再 `divmod`，消除 `0:60` / `59:60`；日志不再用错误的 `size/16000` 估算。
- **热更新**：`_synthesize_guarded` 捕获本次使用的 `Semaphore` 并释放回同一对象，热更新可安全替换新信号量，不会把旧任务的 permit 加到新对象上；`on_unload` 取消定时任务与后台协程。
- **调度器**：启动时先检查 `plugin.enabled`，并立即 tick 当前分钟，避免恰在发送分钟启动时漏跑。
- **`/voice status`**：API 关闭时不再生成/落盘口令。

### 对外 API

- `voice_say` 新增可选 `timeout_ms`（0 = 沿用 `general.timeout`，否则 1000–130000），包住「排队 + 合成 + 后处理」；超时返回 `code=timeout`。
- 所有失败结果新增稳定 `code`（`api_disabled` / `auth_failed` / `empty_text` / `text_too_long` / `invalid_timeout` / `rate_limited` / `empty_after_clean` / `busy` / `timeout` / `synthesis_failed` / `send_failed`），原 `error` 文案保留，旧调用方不受影响。
- 参数追加在末尾（`text, stream_id, return_audio, token, timeout_ms`），不破坏现有位置参数调用。

### 安全

- **临时池路径逃逸**：`PendingItem.from_dict` 拒绝 `C:\...`、`../` 等非平铺文件名；索引读改写加锁，并改为唯一临时名 + `os.replace` 原子写。
- **SSRF 绕过**：`127.1` / `10.1` 等旧式 IPv4 写法按内网处理；`evilxiaomimimo.com` 不再匹配官方域名。
- **文件消息回查**：`_pick_file_id` 按发送者过滤，伪造 `[文件]` 文本不能拉取别人刚传的文件。
- **口令比较**：API token 改用 `hmac.compare_digest`。
- **坏链接**：`urlsplit` 抛 `ValueError` 时只跳过该链接，不再中断整条消息；URL 后的中文不再被吞。

### 性能

- 曲库按 `(path, mtime_ns, size)` 缓存；`_song_tool_ready` 不再每条消息重复解析 `songs.json`。
- 放行名单、@ 称呼只计算一次，热更新时失效。
- 入站下载加 2 路并发闸门，20s 总超时包住信号量排队（不再 4 跳 × 20s 最坏 80s，也不会在 30s Hook 里无限等槽位）。
- 语音下行的 sha256 + base64 移到线程，点歌大文件不卡事件循环。
- 合成 + 后处理合并为 `_synthesize_audio`，删除四处重复分支。
- 参考音频缓存加锁、按实际素材文件做失效指纹、临时文件 + `os.replace` 原子落盘。

### 可维护性

- 新增 `core/atomic.py`，临时池 / 曲库 / API 口令 / 参考缓存统一原子写。
- 意图正则 `compile_patterns([])` 表示“显式关闭”，不再静默回退默认；告警带配置键名。
- 新增 `tests/test_regressions.py`（33 条）覆盖本轮修复；`run_all.py` 自动发现测试文件，避免漏登记。

## 3. 尚未处理（有意识延后）

> 本节两项（结构性拆分、入站下载后台化）本轮**只记录方案，不实施**；原因是风险/收益比不合适，且都需要独立的回归与真机验证窗口。

### 3.1 `plugin.py` 结构性拆分

**现状与原因**

- 拆分前 `plugin.py` 3655 行、约 166 个函数/方法，全部挂在 `MiMoVoicePlugin` 一个类上；本轮修完后约 3850 行。
- 一个类同时承担：生命周期/配置热更、出站 Hook、入站媒体旁路、命令解析、合成编排、参考音频、曲库增删改查、意图注入、定时任务、对外 API。
- 直接代价不是运行时性能，而是**审计与回归成本**：任何改动都要在 3800 行里确认上下文；多人/多分支同时改很容易冲突；新贡献者很难判断一段逻辑属于哪个域。
- 本轮没有做，是因为它**没有用户可感知收益、风险却最高**：搬代码时很容易碰坏 Hook 装饰器、方法名、`self` 状态初始化或导入环，和前面的正确性修复混在一个 diff 里也更难 review。

**可行依据**

- 子代理已核对 SDK 的组件收集逻辑使用 `dir(instance)`，因此 mixin 上的 HookHandler / Tool / API / Command 方法对宿主仍然可见；测试里的 `load_plugin()` 也能直接验证。
- 现有测试覆盖了大部分命令、Hook 和 core 纯逻辑，适合作为“只搬代码、不改行为”的护栏。

**方案（按域拆，3–4 个 PR，每个都独立可回滚）**

1. **songs 域**：`_sing_*`、`_deliver_song`、`_remember_played`、`_load_songs`、`_save_songs`、入站 `collect_song_media` 与 pending 相关方法 → `plugin_songs.py` 的 `SongsMixin`；主类保留 `__init__` 里的共享状态。
2. **commands + api 域**：`_handle_command*`、`_command_*`、`handle_voice_say`/`_api_*` → `plugin_commands.py` / `plugin_api.py`。
3. **scheduler + lifecycle 域**：`_start_scheduler`、`_scheduler_loop`、`on_load`/`on_unload`/`on_config_update` 的注册与编排留在主类，纯调度逻辑进 `plugin_scheduler.py`。
4. 每步只做“移动 + 改导入”，不同时改行为；`plugin.py` 最终保留组合根、共享状态、Hook 入口和跨域编排，目标 < 1500 行，每个 mixin < 800 行。

**风险与验收**

- 风险：Hook 装饰器/`order` 在 MRO 中的解析、`super()` 调用、共享属性初始化顺序、循环导入、mypy 对 mixin 属性的推断。
- 验收：每个 PR 都跑 `ruff check .`、`mypy plugin.py core tests tools`、`python tests/run_all.py`（当前 729 条）并做一次真实加载 smoke test；对外配置、命令、API 行为零变化。
- 如果拆分中发现某个方法强依赖另一个域的私有状态，优先把状态收敛成一个小 `dataclass`，而不是继续互相调用私有方法。

### 3.2 入站音频下载后台化

**现状与原因**

- `collect_song_media` 是 `chat.receive.after_process` 的 OBSERVE Hook（`plugin.py:1909` 起），宿主给它的 `timeout_ms=30000`。
- 语音条走 `binary_data_base64`，是内存解码，很快；文件消息要走 `_resolve_file_url`（回查历史拿 `file_id`）+ `_download_media`（网络下载），**整个网络链路仍在 Hook 内**。
- 本轮已给 `_download_media` 加 2 路并发闸门，并把总超时移到信号量**外层**：默认 20s 现在同时包住排队和下载，最坏情况从“4 跳 × 20s = 80s”收到 20s；原实现先 `acquire` 再起 20s，两个慢下载就能让第三个在 30s Hook 边缘被宿主取消。
- 仍然没有做后台化：真实流量是个人机器人，2 路闸门 + 20s 总超时已经够用；完整 pending 状态机（Hook 返回后的消息快照、在途任务表、add 等待、卸载取消）成本高，收益主要是极端并发下的体验。
- 没做完整后台化还有一个原因：它需要重做 pending 状态机——Hook 返回后消息对象不再保证可用，后台任务要自己持有 URL/字节快照，`/voice sing add` 还要能等到“下载中”的条目。

**方案（单独 PR）**

1. Hook 内只做**纯快照**：解析 session/group/user/segment，语音条直接 `put`；文件消息把 `(url, name, size, session_id, user_id, sender, message_id)` 放进 `PendingCandidate`，不在 Hook 里下载。
2. 后台任务 `_download_candidate(candidate)` 用现有 2 路信号量和总超时下载，完成后 `pool.put`；任务表 `_pending_downloads: dict[key, Task]` 有界（例如 32），done callback 清理，`on_unload` 统一 cancel + await。
3. `_sing_add_locked` 在 `pool.claim` 未命中时，先查同会话的 `_pending_downloads`，最多等 `download_timeout_seconds + 5s`；等到了再 claim，等不到仍走现有历史回查兜底。
4. 第一版只做**进程内任务表**，不持久化；进程重启丢失在途下载，与现在 Hook 超时丢失的语义一致。持久化队列留到有明确需求再做。
5. 测试：慢下载时 Hook 在 100ms 内返回；`add` 能等到完成；下载失败/超时只记日志；`on_unload` 不留下任务。

**验收**

- `collect_song_media` 的 p99 不再受网络影响（只剩解析和内存 `put`）；同时最多 N 个后台下载；`/voice sing add` 的用户可见行为不变；全量测试仍绿。

### 3.3 其他延后项

| 项 | 原因 / 建议 |
|---|---|
| `_sing_add_locked` 持锁做历史下载 | 仅 pending 未命中（回查历史）时触发，频率低；可与 3.2 一起把“认领 + 下载 + 读取”移到锁外，锁内只做容量检查与落盘。 |
| `_postprocess` 与 `_validate_audio` 双重 WAV 解析 | 需要把解析结果（pcm/rate）贯穿后处理，改动面较大；当前 CPU 开销可接受。 |
| 合成队列无等待预算 | `skip_when_busy=false` 时理论上可无限排队；可按 `general.timeout` 给 acquire 加预算，但要区分“用户主动 `/voice say`”和“自动回复”。 |
| `_deliver_voice` text_first 失败会多一条回退提示 | 文字已先发；要彻底解决需把投递结果做成三态（仅文字/语音/都失败）并改 hook。 |
| `ScheduledConfig` 丢弃非法条目、枚举校验策略不一致 | 涉及配置兼容策略（宁可丢弃 vs 启动失败），需要产品决策。 |
| 调度器时区写死本地时间 | 新增 `timezone` 配置会影响既有行为，建议单独发版。 |
| `general.timeout × retry` 与 hook 130s 未交叉校验 | 可在加载时 `min()` 告警；属配置校验增强。 |
| ffmpeg 参考缓存仍可能被外部进程并发写 | 已用 `asyncio.Lock` 串行化插件内构建；外部同时跑 ffmpeg 不在保障范围。 |

## 4. 验证

```bash
ruff check .
mypy plugin.py core tests tools
python tests/run_all.py
```

本次结果：

- `ruff check .`：通过（清理了两个子代理残留的不可访问目录后无警告）。
- `mypy plugin.py core tests tools`：36 个文件 0 错误。
- `python tests/run_all.py`：16 个文件 716 条断言全绿。

## 5. 参考

- 同类插件对标样本：`maibot-voice/mai-tools/_research/`（本地副本，不随仓库发布）。
- 重点采纳：索引 JSON 原子写、口令常量时间比较、有界 FIFO + 配额、配置版本迁移表、失败签名基线。
- 明确不采纳：GPL 代码、`status_code < 500` 即成功的 HTTP 客户端、为“统一”引入新依赖。

## 6. 复核与补充修复（2026-12-10）

> 复核人按「先验证、再改」重跑了全部检查，并对本轮改动逐条对照代码与真机数据。本节只记录复核后的增量修改，前文内容保持不变。

### 6.1 复核结论

- `python tests/run_all.py`：复核时 16 个文件 716 条全绿（本轮全部补充后 731 条）；`ruff check .`、`mypy plugin.py core tests tools`（36 文件）均通过。
- 用 CI 会装的 **SDK 2.12.0**（本地开发装的是 2.22.1）重跑 tests 与 mypy：同样全绿。
- 连 NAS 的 NapCat 实际查了 `get_group_msg_history`：消息带顶层 `user_id`、`sender.user_id`、`time`、`message` 段，`_pick_file_id` 的发送者过滤在当前适配器上成立。

### 6.2 补充修复

| # | 问题 | 修改 |
|---|---|---|
| 1 | `hmac.compare_digest` 的 str 版本只支持 ASCII，非 ASCII 口令会抛 `TypeError`，`voice_say` 直接异常 | `plugin.py` 的令牌比较改为两边 `.encode("utf-8")` 后比较 |
| 2 | `_pick_file_id` 在消息缺 `user_id` 时按空串放行，伪造 `[文件]` 文本仍可拉到别人的文件 | `plugin.py` 增加 `sender.user_id` 兜底；已知发送者时严格要求一致，缺发送者信息不再认领 |
| 3 | `compile_patterns([""])` / 全空白行会回退默认正则，与 `[]` = 显式关闭不一致 | `core/song_intent.py`：空列表与全是空白行都返回空模式；文档同步为「空列表或空行=关闭」 |
| 4 | 配置热更新清空 `_schedule_done` 后又立即补跑当前分钟，可能重复发定时语音 | `plugin.py`：`_start_scheduler(catch_up=False)` / `_scheduler_loop(catch_up)`，热更新不补跑；只有启动（on_load）补跑 |
| 5 | `_sing_add` / `_sing_delete` / `_sing_set` 的 `songs` 参数已无用（函数内重新读盘） | `plugin.py`：去掉这三个包装方法的 `songs` 参数并更新调用点 |
| 6 | 曲库缓存只做 `copy.copy`，别名/标签列表与缓存共享，调用方就地修改会污染缓存 | 新增 `_song_copy`：复制 `aliases` / `tags` 列表后再返回 |
| 7 | 文档口径：CHANGELOG 写「不改变既有行为」但同节列了行为变化；40/24 字上限只在 CHANGELOG | CHANGELOG 改为「有少量用户可见行为变化（见修复）」；README 唱歌点播一节补「歌名 40 / 别名/标签 24」与精确匹配规则 |
| 8 | `download_timeout_seconds` 允许配到 120s，可单独顶穿宿主 30s Hook 预算（排队计入预算后仍然名不副实）；收紧上限又会让旧配置校验失败、插件不激活 | `core/config.py` 把上限从 120 收到 **25**（`ge=3, le=25`，默认 20），并加 `field_validator(mode="before")` 把旧配置里 >25 的值夹到 25 + `add_config_warning`，避免升级即停摆；`config.example.toml` 注释同步；`plugin.py` 的总超时已包住信号量排队 |

### 6.3 新增回归测试

`tests/test_regressions.py` 33 → 48 条，新增：

- `test_pick_file_id_sender_filter`：别人的同名文件不认领、`sender.user_id` 兜底、缺发送者信息不认领。
- `test_api_token_non_ascii`：非 ASCII 口令可正常通过、错误口令仍返回 `auth_failed`。
- `test_intent_blank_lines_disable`：`[""]`、`["  ", ""]`、`"  "` 都按关闭处理。
- `test_song_cache_copy_isolation`：调用方就地 `append` 别名不会污染缓存。
- `test_scheduler_reload_skips_catch_up`：`_scheduler_loop(catch_up=False)` 不补跑当前分钟。
- `test_media_url_bad_url`：`http://[abc/x.mp3` 返回 `bad-url` 而不是中断整条收集。
- `test_download_queue_counts_against_total_timeout`：信号量占满时排队时间计入 20s 总预算，超时后不再发起下载。
- `test_download_timeout_clamped_for_old_config`：旧配置的 60 秒夹到 25 秒并产生告警（不再整份配置校验失败）。

同时修正 `tests/test_songs.py` 的历史消息夹具，补上 NapCat 实际会带的 `user_id`（原先夹具缺这个字段，在新过滤逻辑下会被正确拒绝）。

### 6.4 仍未处理（本次只记录）

- CI 的 `ruff>=0.6` / `mypy>=1.10` 未锁上限，且本地开发装 SDK 2.22.1、CI 装 2.12.x：目前两边都能过，但长期可能漂移。建议把开发依赖锁到与 CI 一致的版本，或在 CI 加 SDK 版本矩阵。
- 第 3 节的延后项（`plugin.py` 拆分、完整入站下载后台化、其余小项）复核后维持延后结论，理由不变；下载链路的低成本护栏（总超时包住信号量排队）已补上，若未来要做完整后台化，再按 3.2 的方案单独 PR。
