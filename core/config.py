"""配置模型：用户可见的所有配置项，以及 ``api_base_url`` 的端点校验。"""

from __future__ import annotations

import ipaddress
import socket
from typing import Dict, List, Literal, Tuple
from urllib.parse import urlsplit

from maibot_sdk import Field, PluginConfigBase
from pydantic import field_validator, model_validator

from . import schedule as _schedule
from .constants import _DEFAULT_API_BASE, DEFAULT_STYLE_INSTRUCTION, PRESET_ALIASES
from .song_intent import DEFAULT_PATTERNS as _INTENT_DEFAULT_PATTERNS
from .song_intent import DEFAULT_RANDOM_PATTERNS as _RANDOM_DEFAULT_PATTERNS

_CONFIG_WARNINGS: List[str] = []

# 0.8.0 起选项值统一用中文显示；旧的英文写法继续接受，加载时自动换算。
_MODE_ALIASES = {"random": "纯随机", "random_llm": "随机+模型", "llm_trigger": "语音优先", "voice_only": "全量语音"}
_MODE_VALUES = ("纯随机", "随机+模型", "语音优先", "全量语音")
_OVERFLOW_ALIASES = {"truncate": "截断", "text": "保留文字"}
_OVERFLOW_VALUES = ("截断", "保留文字")
_ENGLISH_ALIASES = {"keep": "原样", "strip_tics": "只删口癖", "strip": "全部删除"}
_ENGLISH_VALUES = ("原样", "只删口癖", "全部删除")
_FILTER_ALIASES = {"all": "全部", "whitelist": "白名单", "blacklist": "黑名单"}
_FILTER_VALUES = ("全部", "白名单", "黑名单")
_CONTENT_ALIASES = {"text": "固定文本"}
_CONTENT_VALUES = ("固定文本",)


def _canonical_choice(value: object, aliases: Dict[str, str], allowed: Tuple[str, ...], label: str) -> str:
    """把旧英文写法 / 中文写法统一成中文规范值；认不出时抛出可读的错误。"""
    text = str(value or "").strip()
    canonical = aliases.get(text) or aliases.get(text.lower())
    if canonical is None and text in allowed:
        canonical = text
    if canonical is None:
        raise ValueError(f"未知的{label} {value!r}，只能是 {'、'.join(allowed)}")
    return canonical


def add_config_warning(message: str) -> None:
    """记下一条配置告警，启动时由插件统一打印（避免校验器里直接打日志）。"""
    _CONFIG_WARNINGS.append(message)


def drain_config_warnings() -> List[str]:
    """取出并清空当前累积的配置告警。"""
    warnings = list(_CONFIG_WARNINGS)
    _CONFIG_WARNINGS.clear()
    return warnings


class PluginSectionConfig(PluginConfigBase):
    """插件基础开关"""

    __ui_label__ = "基础设置"

    enabled: bool = Field(json_schema_extra={"label": "启用语音回复"}, default=True, description="是否启用语音回复")
    config_version: str = Field(
        json_schema_extra={"label": "配置版本号"}, default="0.8.1", description="配置文件版本号（内部使用，无需修改）"
    )


class GeneralConfig(PluginConfigBase):
    """通用文本与超时设置"""

    __ui_label__ = "通用"

    max_text_length: int = Field(
        json_schema_extra={"label": "单条最大字数"},
        default=300,
        ge=20,
        le=1000,
        description="单条语音可承载的最大文字长度；超长时按 trigger.overflow_policy 处理",
    )
    timeout: float = Field(
        json_schema_extra={"label": "合成超时（秒）"},
        default=25.0,
        ge=3.0,
        le=120.0,
        description="单次语音合成超时（秒）。0.5.4 起固定值、不重试：一条语音只发一次请求，超时即按"
        "delivery.fallback_to_text 回退文字。默认 25 秒——线上成功请求里 20–25 秒区间 0 条，"
        "25 秒与 20 秒等价；只有 6% 的长尾（28–33 秒）会被放弃，换来失败时早 5 秒回文字",
    )


class TriggerConfig(PluginConfigBase):
    """触发策略"""

    __ui_label__ = "触发策略"

    mode: Literal["纯随机", "随机+模型", "语音优先", "全量语音"] = Field(
        json_schema_extra={"label": "触发模式"},
        default="随机+模型",
        description="纯随机=按概率抽签，不把语音工具给模型；"
        "随机+模型（默认）=按概率抽签，同时允许模型自己决定请求语音；"
        "语音优先=默认转语音，模型判断内容更适合文字时改回文字；"
        "全量语音=所有纯文本回复都转语音。兼容旧写法 random / random_llm / llm_trigger / voice_only",
    )
    probability: float = Field(
        json_schema_extra={"label": "随机触发概率"},
        default=0.15,
        ge=0.0,
        le=1.0,
        description="「纯随机」与「随机+模型」模式下，每条回复转语音的概率；建议 0.15 以上，低于 0.1 几乎感知不到",
    )
    decision_ttl: float = Field(
        json_schema_extra={"label": "判定有效期（秒）"},
        default=10.0,
        ge=0.0,
        le=300.0,
        description="判定有效期（秒）：若这条流上一次判定为发语音，接下来这么多秒内的文字回复也沿用「发语音」，避免逐条来回切换；0=每条重新判定",
    )
    short_reply_max_chars: int = Field(
        json_schema_extra={"label": "短句字数上限"},
        default=60,
        ge=0,
        le=400,
        description="超过该字数的回复不转语音（长文本合成慢、超时风险高）；只影响随机抽签这一条路径，模型主动要语音、触发词命中、语音优先/全量语音都不受限制；0=不限制",
    )
    overflow_policy: Literal["截断", "保留文字"] = Field(
        json_schema_extra={"label": "超长处理"},
        default="保留文字",
        description="超过「单条最大字数」时怎么办：截断=截到上限后照常合成；保留文字=这条不转语音、只发文字（默认）。"
        "兼容旧写法 truncate / text",
    )
    english_policy: Literal["原样", "只删口癖", "全部删除"] = Field(
        json_schema_extra={"label": "英文处理"},
        default="只删口癖",
        description="原样=照读，会把 ww/emmm 念成字母；"
        "只删口癖（默认）=删掉 ww/emmm/ohhhhhhh 这类重复口癖，保留 LLM/token/cos 等真词；"
        "全部删除=删掉所有两个字母以上的拉丁串（会误伤真词，慎用）。兼容旧写法 keep / strip_tics / strip",
    )
    random_requires_chinese: bool = Field(
        json_schema_extra={"label": "含英文改发文字"},
        default=True,
        description="随机触发时，清洗后仍含英文字母的回复改为发文字（避免把 token/LLM 念成字母）；"
        "模型主动要语音、语音优先、全量语音都不受此限制；点名那一次也不受限制",
    )
    mention_priority: bool = Field(
        json_schema_extra={"label": "@ / 点名调整概率"},
        default=True,
        description="被 @ 或被点名后，把下一次回复的语音概率直接调整为「点名时语音概率」的数值（默认开）；"
        "只对下一次出站回复生效，用掉或超过「点名优先有效期」即失效",
    )
    mention_probability: float = Field(
        json_schema_extra={"label": "点名时语音概率"},
        default=0.6,
        ge=0.0,
        le=1.0,
        description="点名那一次的语音概率，与 trigger.probability 取较大值；0.6 表示仍有三成多时候回文字",
    )
    mention_ttl_seconds: float = Field(
        json_schema_extra={"label": "点名优先有效期（秒）"},
        default=90.0,
        ge=0.0,
        le=3600.0,
        description="点名带来的概率调整只在这么多秒内有效，且只用一次：下一次回复用掉即清，没用到就到期作废",
    )
    emotion_weighting: bool = Field(
        json_schema_extra={"label": "情绪加权"},
        default=True,
        description="按回复文本的情绪标记（感叹号、连续问号、波浪号、省略号、叠字、拟声词、emoji）"
        "给抽签概率加分（默认开）；判定看清洗前的原始回复，清洗过程会折掉大部分标记",
    )
    emotion_step: float = Field(
        json_schema_extra={"label": "情绪加权步长"},
        default=0.04,
        ge=0.0,
        le=0.2,
        description="每个情绪标记加多少抽签概率，最多计到 emotion_cap",
    )
    emotion_cap: float = Field(
        json_schema_extra={"label": "情绪加权上限"},
        default=0.2,
        ge=0.0,
        le=1.0,
        description="情绪加权最多加多少概率：0.15 的基准最多抬到 0.35",
    )


    @field_validator("mode", mode="before")
    @classmethod
    def _canonical_mode(cls, value: object) -> str:
        return _canonical_choice(value, _MODE_ALIASES, _MODE_VALUES, "触发模式")

    @field_validator("overflow_policy", mode="before")
    @classmethod
    def _canonical_overflow(cls, value: object) -> str:
        return _canonical_choice(value, _OVERFLOW_ALIASES, _OVERFLOW_VALUES, "超长处理")

    @field_validator("english_policy", mode="before")
    @classmethod
    def _canonical_english(cls, value: object) -> str:
        return _canonical_choice(value, _ENGLISH_ALIASES, _ENGLISH_VALUES, "英文处理")

class TriggerWordRule(PluginConfigBase):
    """一条触发词规则：词 + 出现位置。"""

    word: str = Field(
        default="",
        description="触发词（不写正则，按字面匹配）",
        json_schema_extra={"label": "触发词", "placeholder": "例如: 用语音"},
    )
    mode: Literal["任意", "头", "尾"] = Field(
        default="任意",
        description="在文本里的位置：任意=出现在任何地方；头=开头；尾=结尾",
        json_schema_extra={"label": "位置"},
    )

    @field_validator("word", mode="before")
    @classmethod
    def _strip_word(cls, value: object) -> str:
        return str(value or "").strip()

    @field_validator("mode", mode="before")
    @classmethod
    def _normalize_mode(cls, value: object) -> str:
        # 兼容 any / head / tail 与「头部 / 尾部」这些写法，最终收敛到下拉框的三个值
        from . import triggers as _triggers

        mode = _triggers.normalize_mode(value)
        if mode is None:
            raise ValueError(f"未知的位置 {value!r}，只能是「任意」「头」「尾」")
        return _triggers.MODE_LABELS[mode]


class TriggerWordsConfig(PluginConfigBase):
    """触发词引擎（0.5.6）：群里 @ 或点名后，文本里出现触发词就强制这一次回复用语音。"""

    __ui_label__ = "触发词"

    enabled: bool = Field(
        json_schema_extra={"label": "启用触发词"},
        default=True,
        description="是否启用触发词：命中后只让这一次回复用语音，不改消息、不剥词；私聊直接生效，群聊需要 @ 或点名",
    )
    rules: List[TriggerWordRule] = Field(
        default_factory=lambda: [TriggerWordRule(word="用语音", mode="任意")],
        description="群聊里 @ 机器人（或被点名）后，文本命中任意一条就让这次的回复变成语音；默认带一条「用语音」",
        json_schema_extra={"label": "触发词列表", "min_items": 0, "max_items": 50},
    )


class FilterConfig(PluginConfigBase):
    """群聊 / 私聊放行规则"""

    __ui_label__ = "放行规则"

    @field_validator("group_mode", "private_mode", mode="before")
    @classmethod
    def _canonical_filter_mode(cls, value: object) -> str:
        return _canonical_choice(value, _FILTER_ALIASES, _FILTER_VALUES, "放行方式")

    group_mode: Literal["全部", "白名单", "黑名单"] = Field(
        json_schema_extra={"label": "群聊放行方式"},
        default="全部",
        description="全部=所有群都放行；白名单=只有「群号列表」里的群转语音；黑名单=「群号列表」里的群保持文字。"
        "兼容旧写法 all / whitelist / blacklist",
    )
    private_mode: Literal["全部", "白名单", "黑名单"] = Field(
        json_schema_extra={"label": "私聊放行方式"},
        default="全部",
        description="全部=所有私聊都放行；白名单=只有「私聊用户列表」里的人转语音；黑名单=列表里的人保持文字。"
        "兼容旧写法 all / whitelist / blacklist",
    )
    group_ids: List[str] = Field(
        default_factory=list,
        description="群号列表（配合 group_mode 使用）",
        json_schema_extra={"label": "群号列表", "placeholder": "例如: 123456789"},
    )
    private_user_ids: List[str] = Field(
        default_factory=list,
        description="私聊对方的 QQ 号列表（配合 private_mode 使用）",
        json_schema_extra={"label": "私聊用户列表", "placeholder": "例如: 10000002"},
    )


class CommandsConfig(PluginConfigBase):
    """``/voice``、``/vc`` 手动命令（0.5.5 起）"""

    __ui_label__ = "命令"

    enabled: bool = Field(
        json_schema_extra={"label": "启用命令"},
        default=True,
        description="是否响应 /voice 与 /vc 命令；关掉后这两条消息按普通聊天处理",
    )
    admins: List[str] = Field(
        default_factory=list,
        description="允许使用命令的账号列表，可填多个：QQ 号（10000002）或带平台的写法（qq:10000002）；"
        "留空表示谁都不能用（命令会回「未配置管理员」）",
        json_schema_extra={"label": "管理员列表", "placeholder": "例如: 10000002"},
    )
    test_max_chars: int = Field(
        json_schema_extra={"label": "test/say 字数上限"},
        default=200,
        ge=1,
        le=1000,
        description="test / say 一次最多朗读多少字；超过直接拒绝，不会静默截断",
    )


class ApiConfig(PluginConfigBase):
    """对外 API（0.6.0 起）"""

    __ui_label__ = "对外 API"


    enabled: bool = Field(
        json_schema_extra={"label": "启用语音 API"}, default=True, description="是否允许其他插件调用 voice_say"
    )
    @model_validator(mode="before")
    @classmethod
    def _auth_mode_compat(cls, data: object) -> object:
        """兼容 0.8.0 开发期的 ``auth_mode`` 写法（token/off、口令/关闭），换算成开关。"""
        if not isinstance(data, dict) or "auth_mode" not in data:
            return data
        copied = dict(data)
        legacy = copied.pop("auth_mode")
        if "auth_enabled" in copied:
            return copied
        text = str(legacy).strip().lower()
        copied["auth_enabled"] = text not in ("off", "关闭", "false", "0", "no", "")
        return copied

    auth_enabled: bool = Field(
        json_schema_extra={"label": "启用口令校验"},
        default=True,
        description="开=调用 voice_say 必须带对访问口令（默认）；关=不校验口令，任何插件都能调用。"
        "宿主调用 API 时不传调用方身份，关掉校验后无法区分调用方，请只在完全可信的环境里使用。",
    )
    token: str = Field(
        json_schema_extra={"label": "访问口令"},
        default="",
        description="访问口令；留空=自动生成一个随机口令（保存在插件数据目录 api-token.txt，重启沿用，"
        "私聊 /voice status 查看）。填了就按填的校验；关掉口令校验时此值被忽略",
    )
    rate_limit_seconds: float = Field(
        json_schema_extra={"label": "调用间隔（秒）"},
        default=5.0,
        ge=0.0,
        le=60.0,
        description="两次调用的最小间隔（秒），0=不限；拿不到调用方身份，因此是全局限制",
    )


class ScheduleEntry(PluginConfigBase):
    """一条定时语音"""

    enabled: bool = Field(json_schema_extra={"label": "启用"}, default=True, description="是否启用这一条")
    time: str = Field(json_schema_extra={"label": "时间"}, default="08:30", description="发送时间，HH:MM（24 小时制）")
    days: str = Field(
        json_schema_extra={"label": "发送日"},
        default="daily",
        description="发送日：daily / 工作日 / mon-fri / mon,wed,fri / 1-5（1=周一）",
    )
    target: str = Field(
        json_schema_extra={"label": "目标"},
        default="",
        description="群号或 QQ 号，可带 g/u 前缀；不带前缀时先找活跃群、再找私聊",
    )
    text: str = Field(json_schema_extra={"label": "朗读文本"}, default="", description="要朗读的固定文本")
    content: str = Field(
        json_schema_extra={"label": "内容类型"},
        default="固定文本",
        description="目前只支持「固定文本」（按「朗读文本」原样念）；填其他值会在启动时告警并跳过。兼容旧写法 text",
    )

    @field_validator("content", mode="before")
    @classmethod
    def _canonical_content(cls, value: object) -> str:
        """只把旧写法 text 换成中文；认不出的值原样保留，由父级校验跳过该条并告警。"""
        text = str(value or "").strip()
        return _CONTENT_ALIASES.get(text) or _CONTENT_ALIASES.get(text.lower()) or text


class ScheduledConfig(PluginConfigBase):
    """内建定时语音（0.6.0 起）"""

    __ui_label__ = "定时语音"

    enabled: bool = Field(
        json_schema_extra={"label": "启用定时语音"}, default=False, description="按下面的表主动发语音（默认关闭）"
    )
    entries: List[ScheduleEntry] = Field(
        default_factory=list,
        description="最多 20 条；时间/星期/目标/文本非法的条目会在启动时告警并跳过",
        json_schema_extra={"label": "定时条目", "min_items": 0, "max_items": 20},
    )

    @model_validator(mode="after")
    def _check_entries(self) -> "ScheduledConfig":
        kept: List[ScheduleEntry] = []
        for index, entry in enumerate(self.entries, start=1):
            problem = _schedule_entry_problem(entry)
            if problem:
                add_config_warning(f"scheduled.entries 第 {index} 条不可用（{problem}），已跳过")
                continue
            kept.append(entry)
        object.__setattr__(self, "entries", kept)
        return self


def _schedule_entry_problem(entry: ScheduleEntry) -> str:
    """返回该条目的问题描述；空串表示可用。"""
    if _schedule.parse_time(entry.time) is None:
        return "time 应为 HH:MM"
    if _schedule.parse_days(entry.days) is None:
        return "days 写法无法识别"
    if not (entry.target or "").strip():
        return "target 不能为空"
    if not (entry.text or "").strip():
        return "text 不能为空"
    if entry.content != "固定文本":
        return "content 目前只支持「固定文本」"
    return ""


class VoiceConfig(PluginConfigBase):
    """参考音频与音色"""

    __ui_label__ = "音色"

    preset: Literal["理塘王", "可爱少女", "冰糖", "茉莉", "自定义"] = Field(
        json_schema_extra={"label": "音色"},
        default="理塘王",
        description="音色：理塘王（低沉、口音重）、可爱少女（年轻、明亮、偏可爱）、冰糖（偏亮、偏年轻）、茉莉（偏低、更柔和）、"
        "自定义（用 reference_path 指定的文件）；配置文件里写旧写法 keai / cute / bingtang / jasmine / litang / custom 也能读，会自动换成对应的中文名",
    )
    reference_path: str = Field(
        default="reference.wav",
        description="自定义参考音频文件名（仅 preset=custom 时生效），必须放在插件目录内",
        json_schema_extra={"label": "参考音频文件", "placeholder": "例如: reference.wav"},
    )
    reference_strategy: Literal["single_file", "best_single", "balanced", "full_merge"] = Field(
        json_schema_extra={"label": "参考音频策略"},
        default="single_file",
        description="single_file=直接用一个文件（不需要 ffmpeg）；其余三种需要插件目录下有 ffmpeg，从 voices/ 自动截取或拼接参考音频",
    )
    auto_prepare_reference: bool = Field(
        json_schema_extra={"label": "自动整理参考音频"},
        default=True,
        description="开着更稳（默认开）：参考音频是 WAV 且策略为「直接用一个文件」时，发送前自动切成单句、去掉长静音、拼到约 3.7 秒（3–5 秒区间）并把峰值归一到 -3 dBFS，"
        "结果缓存在运行时目录；已经是短而干净的素材则原样使用。实测长参考（8 秒、多段、静音 18%）更容易出现音色漂移和刺耳，建议保持开启",
    )
    style_instruction: str = Field(
        json_schema_extra={"label": "朗读风格指令"},
        default=DEFAULT_STYLE_INSTRUCTION,
        description="随请求发送的朗读风格指令。它决定语速和语气，改动后听感变化很大；留空表示不发送",
    )

    @field_validator("preset", mode="before")
    @classmethod
    def _canonical_preset(cls, value: object) -> str:
        """把旧写法、大小写/空格变体统一收敛成中文名，后续解析参考音频只看中文名。"""
        text = str(value or "").strip()
        if not text:
            return "理塘王"
        canonical = PRESET_ALIASES.get(text) or PRESET_ALIASES.get(text.lower())
        if canonical is None:
            allowed = "、".join(PRESET_ALIASES)
            raise ValueError(f"未知音色 {value!r}，只能是 {allowed}")
        return canonical


class MiMoConfig(PluginConfigBase):
    """MiMo 合成参数"""

    __ui_label__ = "合成参数"

    api_key: str = Field(json_schema_extra={"label": "MiMo 接口密钥"}, default="", description="MiMo 官方 API Key")
    api_base_url: str = Field(
        json_schema_extra={"label": "API 基础地址"},
        default=_DEFAULT_API_BASE,
        description="MiMo API 基础地址，必须是以 https:// 开头的公网地址；写错会自动回退到官方地址",
    )
    allow_private_base_url: bool = Field(
        json_schema_extra={"label": "允许内网地址"},
        default=False,
        description="允许把参考音频发往内网/本机地址（只有自建代理时才需要，打开后会记一条警告）",
    )
    model: str = Field(
        json_schema_extra={"label": "模型名"}, default="mimo-v2.5-tts-voiceclone", description="TTS 模型名"
    )
    audio_format: Literal["mp3", "wav"] = Field(
        json_schema_extra={"label": "音频格式"}, default="mp3", description="返回音频格式"
    )
    temperature: float = Field(
        json_schema_extra={"label": "采样温度"},
        default=0.15,
        ge=0.0,
        le=1.0,
        description="采样温度：越低音色越稳但可能发闷；实测 0.15 最稳，0.6 以上偶尔会听出换人",
    )
    max_concurrent: int = Field(
        json_schema_extra={"label": "并发路数"}, default=1, ge=1, le=4, description="同时合成路数，建议保持 1"
    )
    retry_attempts: int = Field(
        json_schema_extra={"label": "重试次数"},
        default=0,
        ge=0,
        le=3,
        description="仅对 429/5xx/网络错误重试；超时不属于可重试错误（0.5.4 起一条语音只发一次请求）",
    )
    retry_backoff_seconds: float = Field(
        json_schema_extra={"label": "重试退避（秒）"},
        default=1.5,
        ge=0.0,
        le=10.0,
        description="重试退避基数（秒），按 2 的幂指数增长",
    )
    connect_timeout: float = Field(
        json_schema_extra={"label": "连接超时（秒）"},
        default=10.0,
        ge=1.0,
        le=60.0,
        description="建立连接的超时（秒），与整体超时分开",
    )

    @model_validator(mode="after")
    def _check_base_url(self) -> "MiMoConfig":
        cleaned = (self.api_base_url or "").strip() or _DEFAULT_API_BASE
        problem = _api_base_url_problem(cleaned, allow_private=self.allow_private_base_url)
        if problem:
            message = f"mimo.api_base_url 不可用（{problem}），已回退为 {_DEFAULT_API_BASE}"
            add_config_warning(message)
            object.__setattr__(self, "api_base_url", _DEFAULT_API_BASE)
        return self


class DeliveryConfig(PluginConfigBase):
    """发送行为"""

    __ui_label__ = "发送"

    fallback_to_text: bool = Field(
        json_schema_extra={"label": "失败回退文字"}, default=True, description="合成失败/超时时是否回退发送文字"
    )
    keep_text: bool = Field(
        json_schema_extra={"label": "同时发语音和文字"},
        default=False,
        description="开启后每条回复拆成两条消息：一条文字 + 一条语音（默认关，只发语音）；文字要等语音就绪才发，最坏等一个合成超时",
    )
    text_first: bool = Field(
        json_schema_extra={"label": "文字在语音之前"},
        default=True,
        description="同时发文字和语音时的顺序：开=先发文字、再发语音；关=先发语音、再发文字",
    )
    skip_when_busy: bool = Field(
        json_schema_extra={"label": "忙时直接发文字"},
        default=True,
        description="并发已满时直接发文字（True），或排队等待（False，可能把整条回复拖到超时）",
    )
    timbre_match: bool = Field(
        json_schema_extra={"label": "音色对齐"},
        default=True,
        description="按参考音频的频谱给每条合成结果做补偿，让音色更接近参考（默认开）；补偿量始终限制在 ±6 dB 内，偏差太大时会自动减弱",
    )
    timbre_match_strength: float = Field(
        json_schema_extra={"label": "音色对齐强度"},
        default=1.0,
        ge=0.0,
        le=1.0,
        description="音色对齐强度，0=不处理、1=完全对齐；补偿量始终限制在 ±6 dB 以内，"
        "且频谱距离超过 8 dB 后会自动按比例减弱（距离远说明这条本来就偏离参考，硬对齐只会更闷）",
    )
    trim_tail_silence_ms: int = Field(
        json_schema_extra={"label": "裁剪尾部静音（毫秒）"},
        default=250,
        ge=0,
        le=3000,
        description="尾部静音超过这个毫秒数就裁掉（只留 150ms），0=不裁；实测合成尾部静音 94–474ms 不稳定",
    )
    tail_pad_ms: int = Field(
        json_schema_extra={"label": "尾部补静音（毫秒）"},
        default=120,
        ge=0,
        le=1000,
        description="处理完后在尾部补多少毫秒静音，避免播放端把最后一个字吃掉，0=不补",
    )
    peak_normalize: bool = Field(
        json_schema_extra={"label": "峰值归一"},
        default=True,
        description="把每条语音的最大音量统一拉到 -1.5 dBFS，避免有的条小声、有的条刺耳（默认开）",
    )


class SongsConfig(PluginConfigBase):
    """唱歌点播（0.7.0 起）：本地曲库、暂存池与限流"""

    __ui_label__ = "唱歌点播"

    enabled: bool = Field(
        json_schema_extra={"label": "启用唱歌点播"},
        default=False,
        description="是否启用唱歌点播；关闭时 /voice sing 一律回复未开启",
    )
    directory: str = Field(
        json_schema_extra={"label": "曲库目录"},
        default="songs",
        description="曲库目录，相对插件 data 目录；也可以写绝对路径",
    )
    max_songs: int = Field(
        json_schema_extra={"label": "曲库上限（首）"}, default=50, ge=1, le=500, description="曲库最多几首（用户定 50）"
    )
    max_duration_seconds: float = Field(
        json_schema_extra={"label": "单曲时长上限（秒）"},
        default=300.0,
        ge=5.0,
        le=1800.0,
        description="单曲时长上限（秒），默认 5 分钟；实测语音条直发 139.78 秒无碍，不拆分",
    )
    max_file_mb: float = Field(
        json_schema_extra={"label": "单文件大小上限（MB）"},
        default=20.0,
        ge=0.1,
        le=200.0,
        description="单个音频文件大小上限（MB）",
    )
    max_total_mb: float = Field(
        json_schema_extra={"label": "曲库总容量上限（MB）"},
        default=500.0,
        ge=10.0,
        le=10000.0,
        description="曲库总容量上限（MB）：已用容量 + 新文件超过就拒绝入库，提示先删几首",
    )
    downsample: bool = Field(
        json_schema_extra={"label": "入库降采样"},
        default=True,
        description="入站 wav 降采样后再入库（mp3/flac 解不了码，保持原样）；16000 Hz 单声道省 3/4 空间",
    )
    downsample_rate: int = Field(
        json_schema_extra={"label": "降采样采样率（Hz）"},
        default=16000,
        ge=8000,
        le=48000,
        description="降采样目标采样率（Hz）",
    )
    add_window_seconds: float = Field(
        json_schema_extra={"label": "追溯窗口（秒）"},
        default=120.0,
        ge=10.0,
        le=3600.0,
        description="/voice sing add 最多向上追溯多少秒内的那条音频（用户定 120 秒）",
    )
    pending_ttl_seconds: float = Field(
        json_schema_extra={"label": "暂存保留时间（秒）"},
        default=3600.0,
        ge=60.0,
        le=86400.0,
        description="暂存池条目存活时间（秒）",
    )
    pending_max_mb: float = Field(
        json_schema_extra={"label": "暂存总容量上限（MB）"},
        default=300.0,
        ge=10.0,
        le=4096.0,
        description="暂存池总容量上限（MB，用户要求控制总量），超了先删最旧的",
    )
    pending_max_entries: int = Field(
        json_schema_extra={"label": "暂存条目上限"}, default=20, ge=1, le=200, description="暂存池最多保留几条"
    )
    download_timeout_seconds: float = Field(
        json_schema_extra={"label": "下载超时（秒）"},
        default=20.0,
        ge=3.0,
        le=25.0,
        description="下载 QQ 文件链接的超时（秒，3–25）；排队与下载共用这一个预算，上限需低于宿主 30 秒的 Hook 预算",
    )

    @field_validator("download_timeout_seconds", mode="before")
    @classmethod
    def _clamp_download_timeout(cls, value: object) -> object:
        """上限收到 25 秒后，旧配置里更大的值夹到 25 并告警，而不是让整份配置校验失败。"""
        try:
            seconds = float(value) if isinstance(value, (int, float, str)) else None
        except (TypeError, ValueError):
            return value
        if seconds is not None and seconds > 25.0:
            add_config_warning(
                "songs.download_timeout_seconds 上限为 25 秒（排队与下载共用，需低于宿主 30s Hook）；"
                f"配置里的 {seconds:g} 秒已按 25 秒处理"
            )
            return 25.0
        return value

    lookup_file_url: bool = Field(
        json_schema_extra={"label": "自动补文件链接"},
        default=True,
        description=(
            "文件消息没带链接时，通过适配器公开 API 补地址：get_*_msg_history 找回 file_id，"
            "再调 file.get_*_file_url 换下载链接。关掉后只认语音条（和自带链接的文件）"
        ),
    )
    intent_patterns: List[str] = Field(
        json_schema_extra={"label": "点歌意图正则"},
        default_factory=lambda: list(_INTENT_DEFAULT_PATTERNS),
        description="意图层触发正则（每条一行，Python re 语法）；命中后把候选歌名交给模型挑",
    )
    random_patterns: List[str] = Field(
        json_schema_extra={"label": "随机点歌正则"},
        default_factory=lambda: list(_RANDOM_DEFAULT_PATTERNS),
        description="随机点歌的触发正则（每条一行，Python re 语法）；命中后由模型调用随机播放工具",
    )
    intent_names: List[str] = Field(
        json_schema_extra={"label": "额外点名称呼"},
        default_factory=list,
        description=(
            "额外算作「点名」的称呼（bot 昵称通常会自动识别，这里补别名/黑话）；"
            "群里文本包含任一个即视为点名，可不 @ 触发意图层"
        ),
    )
    require_mention: bool = Field(
        json_schema_extra={"label": "群聊需 @ 或点名"},
        default=True,
        description="群里要求被 @ 或点名才触发意图层；关掉后只要正则命中就注入候选（误触发会变多）",
    )
    intent_candidates: int = Field(
        json_schema_extra={"label": "候选数量"},
        default=5,
        ge=1,
        le=10,
        description="意图层命中后，一次给模型几条候选歌名（按匹配度从高到低）；调大更容易挑中想要的歌，但也会多占上下文",
    )
    sing_group_cooldown_seconds: float = Field(
        json_schema_extra={"label": "会话点歌冷却（秒）"},
        default=30.0,
        ge=0.0,
        le=600.0,
        description="同一会话点歌的冷却（秒）",
    )
    sing_user_cooldown_seconds: float = Field(
        json_schema_extra={"label": "个人点歌冷却（秒）"},
        default=10.0,
        ge=0.0,
        le=600.0,
        description="同一个人点歌的冷却（秒）",
    )


def _is_private_host(host: str) -> bool:
    """判断主机名是否指向本机、内网、链路本地或云元数据地址。"""
    lowered = (host or "").strip().strip(".").lower()
    if not lowered:
        return True
    if lowered in {"localhost", "localhost.localdomain"} or lowered.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(lowered)
    except ValueError:
        # 兼容 127.1 / 10.1 / 0x7f.1 这类 inet_aton 能解析、ip_address 不认的旧式 IPv4 写法；
        # 否则带点的缩写会被当成公网主机放行（https://127.1/v1 实测能绕过）。
        try:
            address = ipaddress.ip_address(socket.inet_aton(lowered))
        except OSError:
            # 不含点的裸主机名（例如 docker 服务名）一律按内网处理
            return "." not in lowered
    return bool(
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_multicast
        or address.is_unspecified
    )


def _api_base_url_problem(url: str, *, allow_private: bool) -> str:
    """返回不可用的原因；空字符串表示没问题。"""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "不是合法的地址"
    if parts.scheme not in {"http", "https"}:
        return "不是 http(s) 地址"
    if parts.scheme == "http" and not allow_private:
        return "不是 https"
    host = parts.hostname or ""
    if not host:
        return "缺少主机名"
    if not allow_private and _is_private_host(host):
        return "指向本机或内网地址"
    return ""


class MiMoVoiceConfig(PluginConfigBase):
    """MiMo TTS 语音回复配置"""

    plugin: PluginSectionConfig = Field(default_factory=PluginSectionConfig)
    general: GeneralConfig = Field(default_factory=GeneralConfig)
    trigger: TriggerConfig = Field(default_factory=TriggerConfig)
    filters: FilterConfig = Field(default_factory=FilterConfig)
    voice: VoiceConfig = Field(default_factory=VoiceConfig)
    mimo: MiMoConfig = Field(default_factory=MiMoConfig)
    delivery: DeliveryConfig = Field(default_factory=DeliveryConfig)
    commands: CommandsConfig = Field(default_factory=CommandsConfig)
    triggers: TriggerWordsConfig = Field(default_factory=TriggerWordsConfig)
    api: ApiConfig = Field(default_factory=ApiConfig)
    scheduled: ScheduledConfig = Field(default_factory=ScheduledConfig)
    songs: SongsConfig = Field(default_factory=SongsConfig)


# `from __future__ import annotations` 让 pydantic 收到字符串注解：统一在这里重建一次，
# 宿主加载、单测直接 exec 模块都不会再报 "not fully defined"。
for _config_model in (
    PluginSectionConfig,
    GeneralConfig,
    TriggerConfig,
    TriggerWordRule,
    TriggerWordsConfig,
    FilterConfig,
    VoiceConfig,
    MiMoConfig,
    DeliveryConfig,
    ApiConfig,
    ScheduleEntry,
    ScheduledConfig,
    SongsConfig,
    MiMoVoiceConfig,
):
    _config_model.model_rebuild(_types_namespace=globals())
del _config_model
