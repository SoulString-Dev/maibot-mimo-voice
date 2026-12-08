"""用插件同一套请求参数合成一段「预设音色样音」，给商店页试听用。

不依赖 maibot-plugin-sdk：只读参考音频、拼 MiMo chat/completions 的音频请求。
密钥从环境变量 ``MIMO_API_KEY`` 读（不要写进命令行或日志）。

用法::

    MIMO_API_KEY=... python tools/render_sample.py \
        --reference presets/reference-litang.wav \
        --out samples/sample-litang.mp3 \
        --text "这是 MiMo 语音回复预设语音：理塘王。"

默认参数与 plugin.py 的 ``_synthesize`` 一致：
``mimo-v2.5-tts-voiceclone``、temperature 0.15、默认风格指令、mp3 输出。
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import sys
from pathlib import Path

import aiohttp

STYLE_INSTRUCTION = "用同一个人的音色说话，像平时聊天一样语速稍快、句子连贯，不要拖长尾音，情绪自然。"
DEFAULT_BASE = "https://api.xiaomimimo.com/v1"


def _reference_uri(path: Path) -> str:
    payload = path.read_bytes()
    if len(payload) > 9_500_000:
        raise SystemExit(f"参考音频过大：{len(payload)} 字节（上限 9.5MB）")
    suffix = path.suffix.lower().lstrip(".") or "wav"
    mime = "audio/mpeg" if suffix in {"mp3", "mpeg"} else f"audio/{suffix}"
    return f"data:{mime};base64,{base64.b64encode(payload).decode('ascii')}"


async def render(text: str, reference: Path, out: Path, *, api_key: str, base: str, model: str,
                 audio_format: str, temperature: float, style: str) -> None:
    body = {
        "model": model,
        "messages": [*( [{"role": "user", "content": style}] if style.strip() else [] ),
                     {"role": "assistant", "content": text}],
        "modalities": ["audio"],
        "temperature": temperature,
        "audio": {"format": audio_format, "voice": _reference_uri(reference)},
    }
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}", "api-key": api_key}
    endpoint = base.rstrip("/") if base.rstrip("/").endswith("/chat/completions") else f"{base.rstrip('/')}/chat/completions"
    async with (
        aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=180)) as session,
        session.post(endpoint, json=body, headers=headers) as response,
    ):
        text_body = await response.text()
        if response.status != 200:
            raise SystemExit(f"MiMo TTS 请求失败：{response.status} {' '.join(text_body.split())[:300]}")
        payload = json.loads(text_body)
    try:
        audio = base64.b64decode(payload["choices"][0]["message"]["audio"]["data"], validate=True)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise SystemExit(f"返回里没有音频数据：{exc}") from exc
    if len(audio) < 600:
        raise SystemExit(f"返回音频过短（{len(audio)} 字节），大概是静音")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(audio)
    seconds = len(audio) / 16000  # mp3 的粗估，仅用于日志
    print(f"OK {out} {len(audio)} 字节（约 {seconds:.1f}s，按 128kbps 估）")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True, help="参考音频（wav）")
    parser.add_argument("--out", type=Path, required=True, help="输出文件（.mp3）")
    parser.add_argument("--text", required=True, help="要朗读的文本")
    parser.add_argument("--base", default=os.environ.get("MIMO_API_BASE", DEFAULT_BASE))
    parser.add_argument("--model", default=os.environ.get("MIMO_MODEL", "mimo-v2.5-tts-voiceclone"))
    parser.add_argument("--format", default="mp3", choices=["mp3", "wav"])
    parser.add_argument("--temperature", type=float, default=0.15)
    parser.add_argument("--style", default=STYLE_INSTRUCTION, help="空字符串则不发风格指令")
    args = parser.parse_args(argv)

    api_key = (os.environ.get("MIMO_API_KEY") or "").strip()
    if not api_key:
        print("缺少 MIMO_API_KEY 环境变量", file=sys.stderr)
        return 2
    asyncio.run(render(args.text, args.reference, args.out, api_key=api_key, base=args.base,
                       model=args.model, audio_format=args.format, temperature=args.temperature, style=args.style))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
