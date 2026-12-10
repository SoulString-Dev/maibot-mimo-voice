"""插件常量：阈值、默认值与参考音频参数。

这些值不暴露给用户配置（要么是协议细节，要么改了就破坏音频指标），
所以集中放在一处，避免散落在业务代码里。
"""

from __future__ import annotations

SUPPORTED_REFERENCE_SUFFIXES = {".aac", ".flac", ".m4a", ".mp3", ".mpeg", ".ogg", ".opus", ".wav", ".wma"}
VOICE_SEGMENT_TYPE = "voice"
DEFAULT_STYLE_INSTRUCTION = "用同一个人的音色说话，像平时聊天一样语速稍快、句子连贯，不要拖长尾音，情绪自然。"

_RETRYABLE_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})
# 小于这个字节数的 mp3 基本是空音频（约 0.15 秒），按失败处理。
_MIN_AUDIO_BYTES = 600
_DEFAULT_API_BASE = "https://api.xiaomimimo.com/v1"
# 对外 API voice_say 的单次超时上下限：低于 1s 基本不可能合成完；高于宿主 hook 预算
# （send_service.before_send 的 130s）只会让调用方等到宿主先超时。
_API_MIN_TIMEOUT_MS = 1000
_API_MAX_TIMEOUT_MS = 130000
_MIN_AUDIO_SECONDS = 0.3
# 音频时长上限不是一个固定值：长文本（llm_trigger / voice_only / 模型点名）本来就该更长。
# 这里按“中文字符数 × 0.7 秒”估算，下限 _MAX_AUDIO_SECONDS，上限 _AUDIO_SECONDS_CAP。
_MAX_AUDIO_SECONDS = 20.0
_AUDIO_SECONDS_CAP = 90.0
_AUDIO_SECONDS_PER_CHAR = 0.7
# 各类按会话缓存的上限；超过就整体清空，避免长期运行缓慢泄漏。
_TTL_CACHE_MAX_ENTRIES = 512
_MIN_RMS_DBFS = -40.0
_SILENCE_DBFS = -45.0
_PEAK_TARGET_DBFS = -1.5
_PEAK_GAIN_MIN = 0.25
# +12 dB（4.0）会把安静输出里的呼吸、底噪和削顶一起抬出来（实测单条最多 +4.3 dB 就破音），
# 收到 +6 dB（2.0），剩下的响度差交给软限幅兜底。
_PEAK_GAIN_MAX = 2.0
_TIMBRE_MAX_GAIN_DB = 6.0
# 实测音色距离经常在 6–8 dB：超过这个距离时 EQ 需要的补偿已经顶格，硬怼只会把音色掰闷，
# 所以从这里开始按 dB 比例调低强度。
_TIMBRE_FULL_STRENGTH_DB = 8.0
_PEAK_GAIN_EPSILON = 0.01
# 裁剪后保留的尾音长度：50ms 太短，最后一个字的尾音经常被切掉，留 150ms。
_TAIL_KEEP_SECONDS = 0.15
# 软限幅天花板：超过它的峰值用 tanh 压回，避免 EQ/归一之后出现削顶破音。
_SOFT_LIMIT_CEILING = 0.97

_SCOPE_TTL_SECONDS = 12 * 3600.0
_SCOPE_CACHE_MAX_ENTRIES = 5000
# 内置音色：随插件分发的标准参考音频，统一放在插件根目录的 presets/ 下。
# 键就是配置里显示的中文名，内部不再另设短 id。
PRESET_DIR_NAME = "presets"
PRESET_REFERENCE_FILES = {
    "冰糖": "presets/reference-bingtang.wav",
    "茉莉": "presets/reference-jasmine.wav",
    "理塘王": "presets/reference-litang.wav",
    "可爱少女": "presets/reference-keai.wav",
}
# 内置音色的文件名集合：用来判断"这条参考是不是随版本分发的"（跳过体检与自动瘦身）。
PRESET_REFERENCE_NAMES = frozenset(item.rsplit("/", 1)[-1] for item in PRESET_REFERENCE_FILES.values())
# 配置里只显示中文名；旧写法（含大小写/空格变体）仍然能读，读进来立刻换成中文名。
PRESET_ALIASES = {
    "冰糖": "冰糖",
    "bingtang": "冰糖",
    "茉莉": "茉莉",
    "jasmine": "茉莉",
    "理塘王": "理塘王",
    "litang": "理塘王",
    "可爱少女": "可爱少女",
    "keai": "可爱少女",
    "cute": "可爱少女",
    "自定义": "自定义",
    "custom": "自定义",
}
PRESET_DISPLAY_NAMES = {
    "冰糖": "冰糖",
    "茉莉": "茉莉",
    "理塘王": "理塘王",
    "可爱少女": "可爱少女",
    "自定义": "自定义",
}

_REFERENCE_SAMPLE_RATE = 24000
_REFERENCE_BITRATE_KBPS = 64
_REFERENCE_MAX_CLIP_SECONDS = 15.0
_REFERENCE_BALANCED_CLIP_SECONDS = 3.0
_REFERENCE_SILENCE_DB = -45.0
# single_file 的 WAV 参考自动瘦身：切成单句、拼到 3.7s 左右（上下限 5s），峰值归一 -3 dBFS。
# 依据：线上 8.41s / 4 段 / 18.5% 静音的参考，换到 3.73s 拼接版后盲听与客观离散度都明显更好。
_REFERENCE_PREPARE_TARGET_SECONDS = 3.7
_REFERENCE_PREPARE_MAX_SECONDS = 5.0
_REFERENCE_PREPARE_PEAK_DBFS = -3.0
_REFERENCE_PREPARE_MIN_SEGMENT_SECONDS = 0.25
_REFERENCE_PREPARE_GAP_SECONDS = 0.15
# 参考音频体检门槛：超过任一条就在启动时告警（不是阻断）。
_REFERENCE_WARN_SECONDS = 6.0
_REFERENCE_WARN_SILENCE_RATIO = 0.15
_REFERENCE_WARN_LONGEST_SILENCE_SECONDS = 0.4
_FFMPEG_BIN = "ffmpeg"
# MiMo 侧参考音频 Base64 上限约 10MB，留一点余量。
_REFERENCE_MAX_BYTES = int(9.5 * 1024 * 1024)

# 超时策略在 0.5.4 收敛成"一次请求 + 固定超时"：
# 11-06 的名额实验（docs/analysis-dual-draft.md）确认 MiMo 每个账号的 TTS 并发名额只有 1，
# 第二条并发请求 0.3–0.5 秒内被 429 拒绝；而客户端超时后，服务端那条仍在生成、仍占名额
# （实测单条最长 72.7 秒）。所以"按 p80 动态调超时"（0.5.3 的 12–25 秒）和"超时后补发"
# 都失去了意义——补发只会撞 429，动态值也只是在猜"自己愿意等多久"。
# 现在只保留一个固定超时（general.timeout，默认 25 秒），失败即回退文字。

# 触发词窗口（0.5.6）：从收到消息到这条回复出站，比"开始合成"多了 planner / LLM 的耗时，
# 所以在 general.timeout 之上再留 10 秒；过期即作废，不会把十分钟后的无关回复也变成语音。
_TRIGGER_TTL_MARGIN_SECONDS = 10.0
_TRIGGER_MIN_INTERVAL_SECONDS = 5.0

# 意图层（0.7.0）：入站线索（文本 + @ 状态）保留多久等 planner 来取；同一会话最多多久注入一次候选
_SONG_CUE_TTL_SECONDS = 180.0
_INTENT_MIN_INTERVAL_SECONDS = 30.0
# 命中意图后播放工具的可见窗口（秒）
_INTENT_ARMED_TTL_SECONDS = 120.0

# 随机点歌时每个会话记住最近几首、用来避开（用户 2026-11-20 定：最近 3 首）
_SING_RECENT_KEEP = 3

# 唱歌点播的后台维护：多久扫一次暂存池/回收站，回收站里的文件保留多久
_SONG_HOUSEKEEPING_SECONDS = 600.0
_SONG_TRASH_TTL_SECONDS = 7 * 86400.0

# 音频下载最多跟随几次跳转（每一跳都重新校验主机，见 plugin._media_url_problem）
_MAX_REDIRECT_HOPS = 3
# 宿主配置里能读到 bot 昵称时的候选路径（容器内 / 本地开发）
_MAIBOT_CONFIG_PATHS = ("/MaiMBot/config/bot_config.toml", "config/bot_config.toml")

# 并存（0.6.0）：文字与语音分两条消息发。一条消息里混 [text, voice] 时，适配器可能只
# 落地语音段（2026-11-16 线上实测），所以语音先时等这么久再补文字，避免两条抢顺序。
_KEEP_TEXT_DELAY_SECONDS = 1.5

# 插件自己发的文字（并存文字段、命令回执、定时文字）会再次经过 send_service.before_send，
# 如果不认出来，就会被当成模型回复再转成语音（2026-11-17 线上：一条回复连出 2–3 条语音）。
# 发出前记一笔「这条文字是我们自己发的」，钩子见到同样的 (会话, 文字) 就跳过，用后即删。
_SELF_SENT_TEXT_TTL_SECONDS = 10.0
_SELF_SENT_MAX_ENTRIES = 128
