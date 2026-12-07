"""配置侧测试：默认值、api_base_url 守卫、告警去重、版本一致性。"""
from __future__ import annotations

import json
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from __bootstrap import REPO_ROOT, Checker, config_module, load_plugin, make_plugin

module = load_plugin()
cfg = config_module(module)
constants = sys.modules[f"{module.__name__}.core.constants"]

checker = Checker("配置侧")

# ---------------------------------------------------------------- 默认值
plugin, config, _ = make_plugin(module)
defaults = {
    "config_version": config.plugin.config_version,
    "mode": config.trigger.mode,
    "probability": config.trigger.probability,
    "english_policy": config.trigger.english_policy,
    "random_requires_chinese": config.trigger.random_requires_chinese,
    "mention_priority": config.trigger.mention_priority,
    "mention_probability": config.trigger.mention_probability,
    "mention_ttl_seconds": config.trigger.mention_ttl_seconds,
    "emotion_weighting": config.trigger.emotion_weighting,
    "emotion_step": config.trigger.emotion_step,
    "emotion_cap": config.trigger.emotion_cap,
    "decision_ttl": config.trigger.decision_ttl,
    "max_text_length": config.general.max_text_length,
    "timeout": config.general.timeout,
    "temperature": config.mimo.temperature,
    "timbre_match": config.delivery.timbre_match,
    "trim_tail_silence_ms": config.delivery.trim_tail_silence_ms,
    "tail_pad_ms": config.delivery.tail_pad_ms,
    "peak_normalize": config.delivery.peak_normalize,
    "api_base_url": config.mimo.api_base_url,
    "allow_private_base_url": config.mimo.allow_private_base_url,
    "commands_enabled": config.commands.enabled,
    "commands_admins": config.commands.admins,
    "commands_test_max_chars": config.commands.test_max_chars,
    "triggers_enabled": config.triggers.enabled,
    "triggers_rules": [(r.word, r.mode) for r in config.triggers.rules],
    "delivery_keep_text": config.delivery.keep_text,
    "delivery_text_first": config.delivery.text_first,
    "api_enabled": config.api.enabled,
    "api_token": config.api.token,
    "api_rate_limit_seconds": config.api.rate_limit_seconds,
    "scheduled_enabled": config.scheduled.enabled,
    "scheduled_entries": [(e.time, e.days, e.target, e.text) for e in config.scheduled.entries],
}
expected = {
    "mode": "随机+模型",
    "probability": 0.15,
    "english_policy": "只删口癖",
    "random_requires_chinese": True,
    "mention_priority": True,
    "mention_probability": 0.6,
    "mention_ttl_seconds": 90.0,
    "emotion_weighting": True,
    "emotion_step": 0.04,
    "emotion_cap": 0.2,
    "decision_ttl": 10.0,
    "max_text_length": 300,
    "timeout": 25.0,
    "temperature": 0.15,
    "timbre_match": True,
    "trim_tail_silence_ms": 250,
    "tail_pad_ms": 120,
    "peak_normalize": True,
    "api_base_url": "https://api.xiaomimimo.com/v1",
    "allow_private_base_url": False,
    "commands_enabled": True,
    "commands_admins": [],
    "commands_test_max_chars": 200,
    "triggers_enabled": True,
    "triggers_rules": [("用语音", "任意")],
    "delivery_keep_text": False,
    "delivery_text_first": True,
    "api_enabled": True,
    "api_token": "",
    "api_rate_limit_seconds": 5.0,
    "scheduled_enabled": False,
    "scheduled_entries": [],
}
for key, want in expected.items():
    checker.equal(f"默认 {key}", defaults[key], want)

# ---------------------------------------------------------------- 定时条目校验
cfg.drain_config_warnings()
scheduled = cfg.MiMoVoiceConfig(scheduled={"entries": [
    {"time": "08:30", "days": "daily", "target": "g123", "text": "早安"},
    {"time": "25:00", "days": "daily", "target": "g123", "text": "时间错"},
    {"time": "09:00", "days": "周末", "target": "g123", "text": "周末"},
    {"time": "10:00", "days": "daily", "target": "", "text": "没目标"},
    {"time": "11:00", "days": "daily", "target": "g123", "text": "内容错", "content": "llm"},
]})
warnings = cfg.drain_config_warnings()
checker.equal("合法条目保留", [(e.time, e.days) for e in scheduled.scheduled.entries],
              [("08:30", "daily"), ("09:00", "周末")])
checker.equal("非法条目各告警一次", len(warnings), 3)

# ---------------------------------------------------------------- 音色别名
checker.equal("默认音色是理塘王", cfg.MiMoVoiceConfig().voice.preset, "理塘王")
for raw, want in (
    ("冰糖", "冰糖"),
    ("茉莉", "茉莉"),
    ("理塘王", "理塘王"),
    ("自定义", "自定义"),
    ("bingtang", "冰糖"),
    ("jasmine", "茉莉"),
    (" Litang ", "理塘王"),
    ("可爱少女", "可爱少女"),
    ("keai", "可爱少女"),
    (" CUTE ", "可爱少女"),
    ("CUSTOM", "自定义"),
):
    checker.equal(f"音色别名 {raw!r}", cfg.MiMoVoiceConfig(voice={"preset": raw}).voice.preset, want)
builtin_files = {path.name for path in (REPO_ROOT / "presets").glob("reference-*.wav")}
checker.check("内置音色文件齐全（presets/）",
              {"reference-bingtang.wav", "reference-jasmine.wav", "reference-litang.wav", "reference-keai.wav"} <= builtin_files,
              f"{sorted(builtin_files)}")
checker.equal("内置音色清单与新布局一致",
              set(constants.PRESET_REFERENCE_FILES.values()),
              {"presets/reference-bingtang.wav", "presets/reference-jasmine.wav",
     "presets/reference-litang.wav", "presets/reference-keai.wav"})

# ---------------------------------------------------------------- 地址守卫
checker.equal("官方地址放行", cfg._api_base_url_problem("https://api.xiaomimimo.com/v1", allow_private=False), "")
checker.equal("http 被拒", cfg._api_base_url_problem("http://api.xiaomimimo.com/v1", allow_private=False), "不是 https")
for bad in ("https://localhost:8000", "https://127.0.0.1/v1", "https://192.168.1.10/v1", "https://169.254.169.254/latest", "https://[::1]/v1"):
    checker.equal(f"内网被拒 {bad}", cfg._api_base_url_problem(bad, allow_private=False), "指向本机或内网地址")
checker.equal("允许私有后放行", cfg._api_base_url_problem("http://192.168.1.10:8000/v1", allow_private=True), "")

# 非法地址在构造配置时就回退，并留下告警
bad_config = cfg.MiMoVoiceConfig(mimo={"api_base_url": "http://127.0.0.1:8000"})
checker.equal("非法配置回退官方地址", bad_config.mimo.api_base_url, "https://api.xiaomimimo.com/v1")
warnings = list(cfg._CONFIG_WARNINGS)
checker.check("回退时写入配置告警", any("api_base_url" in item for item in warnings), f"{warnings[:2]}")
cfg._CONFIG_WARNINGS.clear()

# ---------------------------------------------------------------- 告警去重
inst, _, logger = make_plugin(module)
inst._warn_once("demo:path", "第一次 %s", "a")
inst._warn_once("demo:path", "第二次 %s", "b")
inst._warn_once("demo:other", "另一类")
checker.equal("同一 key 只打一次，不同 key 各打一次", logger.messages("warning"), ["第一次 a", "另一类"])

# 配置告警按桶去重：同类只展开一条
cfg._CONFIG_WARNINGS.extend(
    [
        "mimo.api_base_url: 第 1 条",
        "mimo.api_base_url: 第 2 条",
        "general.timeout: 第 3 条",
        "general.max_text_length: 第 4 条",
    ]
)
inst2, _, logger2 = make_plugin(module)
inst2._flush_config_warnings()
checker.equal(
    "配置告警按节去重",
    logger2.messages("warning"),
    ["mimo.api_base_url: 第 1 条", "general.timeout: 第 3 条", "general.max_text_length: 第 4 条"],
)
checker.equal("清理后桶为空", cfg._CONFIG_WARNINGS, [])

# ---------------------------------------------------------------- 版本一致性
manifest = json.loads((REPO_ROOT / "_manifest.json").read_text(encoding="utf-8"))
template = tomllib.loads((REPO_ROOT / "config.example.toml").read_text(encoding="utf-8"))
checker.equal("manifest 版本", manifest["version"], config.plugin.config_version)
checker.equal("模板 config_version", template["plugin"]["config_version"], config.plugin.config_version)
checker.equal("sdk 上限不含 99 后缀", manifest["sdk"]["max_version"], "2.12.99")
checker.check("模板键集合包含模型全部字段", set(template.keys()) == {
    "plugin", "general", "trigger", "filters", "voice", "mimo", "delivery", "commands", "triggers",
    "api", "scheduled", "songs"
}, f"{sorted(template.keys())}")

# ---------------------------------------------------------------- 配置页文案（0.8.0）
CJK = re.compile(r"[\u4e00-\u9fff]")
section_models = [
    getattr(cfg, name)
    for name in (
        "PluginSectionConfig",
        "GeneralConfig",
        "TriggerConfig",
        "TriggerWordsConfig",
        "FilterConfig",
        "CommandsConfig",
        "ApiConfig",
        "ScheduledConfig",
        "VoiceConfig",
        "MiMoConfig",
        "DeliveryConfig",
        "SongsConfig",
    )
]


def field_label(model, field_name: str) -> str:
    field = model.model_fields[field_name]
    extra = field.json_schema_extra
    if not isinstance(extra, dict):
        return ""
    return str(extra.get("label") or "")


missing_sections = [model.__name__ for model in section_models if not CJK.search(str(getattr(model, "__ui_label__", "")))]
checker.equal("配置页小节标题全中文", missing_sections, [])
missing_fields = [
    f"{model.__name__}.{name}"
    for model in section_models
    for name in model.model_fields
    if not CJK.search(field_label(model, name))
]
checker.equal("配置页字段 label 全中文", missing_fields, [])
missing_items = [
    f"{model.__name__}.{name}"
    for model in (cfg.TriggerWordRule, cfg.ScheduleEntry)
    for name in model.model_fields
    if not CJK.search(field_label(model, name))
]
checker.equal("列表项子字段 label 全中文", missing_items, [])
checker.check("口令校验默认开", config.api.auth_enabled is True)

# ---------------------------------------------------------------- 选项兼容（0.8.0）
compat = cfg.MiMoVoiceConfig(
    trigger={"mode": "random", "overflow_policy": "truncate", "english_policy": "keep"},
    filters={"group_mode": "whitelist", "private_mode": "blacklist"},
    api={"auth_mode": "off"},
    scheduled={"entries": [
        {"time": "08:30", "days": "daily", "target": "g1", "text": "旧写法", "content": "text"},
    ]},
)
checker.equal("旧英文 mode 换算", compat.trigger.mode, "纯随机")
checker.equal("旧英文超长处理换算", compat.trigger.overflow_policy, "截断")
checker.equal("旧英文英文策略换算", compat.trigger.english_policy, "原样")
checker.equal("旧英文群放行换算", compat.filters.group_mode, "白名单")
checker.equal("旧英文私聊放行换算", compat.filters.private_mode, "黑名单")
checker.check("旧英文 auth_mode=off 换算成关闭校验", compat.api.auth_enabled is False)
checker.check("旧英文 auth_mode=token 换算成开启校验", cfg.MiMoVoiceConfig(api={"auth_mode": "token"}).api.auth_enabled is True)
checker.check("口令校验可以直接写开关", cfg.MiMoVoiceConfig(api={"auth_enabled": False}).api.auth_enabled is False)
checker.check("开关与旧写法同时出现时以开关为准", cfg.MiMoVoiceConfig(api={"auth_enabled": True, "auth_mode": "off"}).api.auth_enabled is True)
checker.equal("旧 text 内容类型换算", compat.scheduled.entries[0].content, "固定文本")
cn = cfg.MiMoVoiceConfig(trigger={"mode": "全量语音"}, api={"auth_mode": "口令"})
checker.equal("中文写法原样接受", (cn.trigger.mode, cn.api.auth_enabled), ("全量语音", True))
compat.filters.group_mode = "whitelist"
checker.equal("热更新赋值也换算", compat.filters.group_mode, "白名单")
try:
    cfg.MiMoVoiceConfig(trigger={"mode": "bogus"})
    checker.check("未知触发模式报错", False)
except Exception as exc:
    checker.check("未知触发模式报错", "触发模式" in str(exc), str(exc)[:60])

sys.exit(checker.report())
