"""对外 API 测试：开关、口令、长度、限流、只合成 / 发送。"""

from __future__ import annotations

import asyncio
import base64
import io
import time
import wave

from __bootstrap import Checker, FakeCtx, FakeLogger, load_plugin, make_plugin, temp_dir


def wav_bytes(seconds: float = 1.0, rate: int = 24000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x00" * int(rate * seconds))
    return buffer.getvalue()


def make_ready(module, *, auth_off: bool = True, **overrides):
    """默认关掉口令校验：这些用例测的是长度/限流/发送，不是认证。"""
    if auth_off and "api" not in overrides:
        overrides["api"] = {"auth_enabled": False}
    plugin, config, logger = make_plugin(module, **overrides)
    return plugin, config, logger


def stub_synthesis(plugin, audio: bytes) -> None:
    async def fake(text: str) -> bytes:
        return audio

    plugin.__dict__["_synthesize_guarded"] = fake
    plugin.__dict__["_postprocess"] = lambda data: data


def call(plugin, **kwargs):
    return asyncio.run(plugin.handle_voice_say(**kwargs))


def test_api(module) -> int:
    check = Checker("对外 API：voice_say")

    disabled, _config, _logger = make_ready(module, api={"enabled": False})
    check.check("关闭时拒绝", "已关闭" in call(disabled, text="你好")["error"])
    check.equal("关闭时带 code", call(disabled, text="你好")["code"], "api_disabled")

    token_plugin, _config, _logger = make_ready(module, api={"token": "s3cret"})
    stub_synthesis(token_plugin, wav_bytes())
    check.check("口令不对被拒", "token" in call(token_plugin, text="你好", token="wrong")["error"])
    check.equal("口令不对带 code", call(token_plugin, text="你好", token="wrong")["code"], "auth_failed")
    check.check("口令正确放行", call(token_plugin, text="你好", token="s3cret")["success"])

    empty, _config, _logger = make_ready(module)
    stub_synthesis(empty, wav_bytes())
    check.check("空文本被拒", not call(empty, text="   ")["success"])
    check.equal("空文本带 code", call(empty, text="   ")["code"], "empty_text")

    long_plugin, _config, _logger = make_ready(module, general={"max_text_length": 20})
    stub_synthesis(long_plugin, wav_bytes())
    check.check("超长被拒", "太长" in call(long_plugin, text="字" * 21)["error"])
    check.equal("超长带 code", call(long_plugin, text="字" * 21)["code"], "text_too_long")

    rate, _config, _logger = make_ready(module, api={"rate_limit_seconds": 30.0, "auth_enabled": False})
    stub_synthesis(rate, wav_bytes())
    rate.__dict__["_api_last_call"] = time.monotonic()
    check.check("限流生效", not call(rate, text="你好")["success"])
    check.equal("限流带 code", call(rate, text="你好")["code"], "rate_limited")
    rate.__dict__["_api_last_call"] = 0.0
    check.check("间隔足够放行", call(rate, text="你好")["success"])

    timeout_plugin, _config, _logger = make_ready(
        module, api={"rate_limit_seconds": 0.0, "auth_enabled": False}
    )

    async def slow_synth(_text: str) -> bytes:
        await asyncio.sleep(0.2)
        return wav_bytes()

    timeout_plugin.__dict__["_synthesize_guarded"] = slow_synth
    timeout_plugin.__dict__["_postprocess"] = lambda data: data
    original_min = module._API_MIN_TIMEOUT_MS
    module._API_MIN_TIMEOUT_MS = 10
    try:
        timed = call(timeout_plugin, text="你好", timeout_ms=50)
    finally:
        module._API_MIN_TIMEOUT_MS = original_min
    check.check("timeout_ms 生效", not timed["success"] and timed["code"] == "timeout", str(timed))
    check.check("timeout_ms 合法值放行", call(timeout_plugin, text="你好", timeout_ms=1000)["success"])
    check.equal(
        "timeout_ms 太低被拒",
        call(timeout_plugin, text="你好", timeout_ms=50)["code"],
        "invalid_timeout",
    )
    bad_timeout = call(timeout_plugin, text="你好", timeout_ms=130001)
    check.check("timeout_ms 越界被拒", bad_timeout["code"] == "invalid_timeout", str(bad_timeout))
    check.equal(
        "timeout_ms 非整数被拒",
        call(timeout_plugin, text="你好", timeout_ms="abc")["code"],
        "invalid_timeout",
    )

    audio_plugin, _config, _logger = make_ready(module)
    stub_synthesis(audio_plugin, wav_bytes(2.0))
    result = call(audio_plugin, text="你好", return_audio=True, timeout_ms=0)
    check.check("只合成成功", result["success"])
    check.equal("返回时长", round(result["seconds"], 1), 2.0)
    payload = base64.b64decode(result["audio_base64"])
    check.check("返回的是 WAV", payload[:4] == b"RIFF")
    check.equal("只合成不发送", len(audio_plugin.ctx.send.hybrids), 0)

    send_plugin, _config, _logger = make_ready(
        module, api={"rate_limit_seconds": 0.0, "auth_enabled": False}
    )
    stub_synthesis(send_plugin, wav_bytes())
    result = call(send_plugin, text="你好", stream_id="s1")
    check.check("发送成功", result["success"])
    check.equal("发到指定会话", send_plugin.ctx.send.hybrids[-1][0], "s1")
    check.check("发送时不返回 base64", "audio_base64" not in result)

    async def false_send(*_args, **_kwargs):
        return {"sent": False}

    send_plugin.ctx.send.hybrid = false_send
    failed_send = call(send_plugin, text="你好", stream_id="s1")
    check.check("发送失败带 code", failed_send["code"] == "send_failed", str(failed_send))

    busy, _config, _logger = make_ready(
        module, api={"rate_limit_seconds": 0.0, "auth_enabled": False}
    )

    async def busy_synth(text: str) -> bytes:
        raise module._SynthesisBusy("已有语音正在合成")

    busy.__dict__["_synthesize_guarded"] = busy_synth
    check.check("忙时返回失败", not call(busy, text="你好")["success"])
    check.equal("忙时带 code", call(busy, text="你好")["code"], "busy")

    failing, _config, _logger = make_ready(
        module, api={"rate_limit_seconds": 0.0, "auth_enabled": False}
    )

    async def boom(text: str) -> bytes:
        raise RuntimeError("上游炸了")

    failing.__dict__["_synthesize_guarded"] = boom
    check.check("异常转成失败结果", "上游炸了" in call(failing, text="你好")["error"])
    check.equal("异常带 code", call(failing, text="你好")["code"], "synthesis_failed")
    # ---------------------------------------------------------- 随机口令（0.8.0）
    with temp_dir() as root:
        auto, _config, _logger = make_ready(module, auth_off=False)
        auto.__dict__["_ctx"] = FakeCtx(FakeLogger(), data_dir=root)
        stub_synthesis(auto, wav_bytes())
        generated = auto.api_token()
        check.equal("自动口令长度", len(generated) >= 20, True)
        check.equal("自动口令已落盘", (root / "api-token.txt").read_text(encoding="utf-8").strip(), generated)
        check.check("不带口令被拒", "token" in call(auto, text="你好")["error"])
        check.check("带上自动口令放行", call(auto, text="你好", token=generated)["success"])

        again, _config, _logger = make_ready(module, auth_off=False)
        again.__dict__["_ctx"] = FakeCtx(FakeLogger(), data_dir=root)
        check.equal("重启沿用同一口令", again.api_token(), generated)

    declared, _config, _logger = make_ready(module, api={"token": "fixed-token"})
    check.equal("配置的口令优先", declared.api_token(), "fixed-token")

    opened, _config, _logger = make_ready(module, api={"auth_enabled": False})
    stub_synthesis(opened, wav_bytes())
    check.equal("off 时不生成口令", opened.api_token(), "")
    check.check("off 时不带口令也放行", call(opened, text="你好")["success"])

    status_text = module._commands.render_status(
        module._commands.StatusSnapshot(
            version="0.8.0", preset="理塘王", reference="r.wav", mode="random_llm", probability=0.15,
            short_reply_max_chars=60, english_policy="strip_tics", timeout=25.0, max_concurrent=1,
            mention_enabled=True, mention_probability=0.6, emotion_enabled=True, emotion_step=0.04,
            emotion_cap=0.2, trigger_enabled=False, trigger_ttl=90.0, trigger_rules=(),
            trigger_active=False, session_on=True, session_label="私聊", api_enabled=True,
            api_auth_enabled=True, api_token="abc123",
        )
    )
    check.check("status 显示口令", "abc123" in status_text)
    off_text = module._commands.render_status(
        module._commands.StatusSnapshot(
            version="0.8.0", preset="理塘王", reference="r.wav", mode="random_llm", probability=0.15,
            short_reply_max_chars=60, english_policy="strip_tics", timeout=25.0, max_concurrent=1,
            mention_enabled=True, mention_probability=0.6, emotion_enabled=True, emotion_step=0.04,
            emotion_cap=0.2, trigger_enabled=False, trigger_ttl=90.0, trigger_rules=(),
            trigger_active=False, session_on=True, session_label="私聊", api_enabled=True,
            api_auth_enabled=False, api_token="",
        )
    )
    check.check("status 标明认证关闭", "认证=关闭" in off_text)
    return check.report()


def run(module) -> int:
    return test_api(module)


if __name__ == "__main__":
    raise SystemExit(run(load_plugin()))
