"""回归测试：2026-12 代码审查中修掉的正确性/安全问题。

每个用例都对应一个曾经可复现的缺陷，改坏了会在这里先红。
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from __bootstrap import Checker, FakeCtx, FakeLogger, load_plugin, make_plugin, temp_dir

module = load_plugin()
lib = sys.modules[f"{module.__name__}.core.song_library"]
intent = sys.modules[f"{module.__name__}.core.song_intent"]
pending_mod = sys.modules[f"{module.__name__}.core.pending"]
text_mod = sys.modules[f"{module.__name__}.core.text"]
config_mod = sys.modules[f"{module.__name__}.core.config"]

checker = Checker("回归：审查修复")


def song(name: str, *, file_name: str = "a.wav", duration: float = 60.0, sid: str = "s1"):
    return lib.Song(id=sid, name=name, file=file_name, duration_s=duration)


def test_song_library_rules() -> None:
    # 59.6s 以前会显示 0:60；3599.5s 显示 59:60。
    checker.equal("时长 59.6s", song("x", duration=59.6).label().split(" · ")[1], "1:00")
    checker.equal("时长 3599.5s", song("x", duration=3599.5).label().split(" · ")[1], "60:00")

    songs = [song("晴天", sid="a"), song("晴天娃娃", sid="b")]
    checker.equal("精确同名只取第一层", [item.name for item in lib.best_matches(songs, "晴天")], ["晴天"])
    checker.check(
        "模糊匹配仍返回全部",
        {item.name for item in lib.match_songs(songs, "晴天")} == {"晴天", "晴天娃娃"},
    )

    too_long, error = lib.add_song(
        [], "长" * (lib.MAX_SONG_NAME + 1), file_name="a.wav", duration_s=1.0,
        added_by="u", now=0.0, max_songs=10,
    )
    checker.check("超长歌名被拒", too_long is None and "太长" in error)

    target = song("雨爱", sid="a")
    target.aliases = ["小雨"]
    renamed, error = lib.set_song_field([target], "雨爱", "name", "小雨")
    checker.check("改名不能撞自己的别名", renamed is None and "别名" in error)

    # 删除提示与实现对齐：tag 也要能识别出“这是别名/标签”。
    tagged = song("雨爱", sid="a")
    tagged.tags = ["情歌"]
    gone, error = lib.delete_song([tagged], "情歌")
    checker.check("按标签删除给出正确提示", gone is None and "标签" in error)


def test_text_url() -> None:
    cleaned = text_mod.sanitize_for_tts("看这个https://a.com很棒", "原样")
    checker.equal("URL 后接中文不被吞", cleaned, "看这个很棒。")


def test_intent_empty_disables() -> None:
    patterns, warnings = intent.compile_patterns([])
    checker.check("空列表=关闭意图层", patterns == [] and warnings == [])


def test_private_host_legacy_ipv4() -> None:
    checker.check("127.1 视为本机", config_mod._is_private_host("127.1"))
    checker.check("10.1 视为内网", config_mod._is_private_host("10.1"))
    checker.check("公网域名放行", not config_mod._is_private_host("example.com"))


def test_pending_index_guard() -> None:
    base = {"sha256": "a" * 64, "duration_s": 1.0, "size": 10}
    checker.check(
        "Windows 绝对路径被拒",
        pending_mod.PendingItem.from_dict({**base, "file": r"C:\Windows\win.ini"}) is None,
    )
    checker.check(
        "上级目录被拒",
        pending_mod.PendingItem.from_dict({**base, "file": "../etc/passwd"}) is None,
    )
    checker.check(
        "索引文件本身不能被当成音频",
        pending_mod.PendingItem.from_dict({**base, "file": "index.json"}) is None,
    )
    ok = pending_mod.PendingItem.from_dict({**base, "file": "abc.wav"})
    checker.check("正常平铺文件名通过", ok is not None and ok.file == "abc.wav")


def test_pending_concurrent_put() -> None:
    from concurrent.futures import ThreadPoolExecutor

    with temp_dir() as root:
        pool = pending_mod.PendingPool(root / "pending")
        with ThreadPoolExecutor(max_workers=8) as executor:
            list(
                executor.map(
                    lambda index: pool.put(
                        f"audio-{index}".encode(),
                        suffix=".wav",
                        duration_s=1.0,
                        session_id=f"s{index}",
                        user_id="",
                    ),
                    range(8),
                )
            )
        checker.equal("并发写入不丢索引", len(pool.items()), 8)


def test_load_songs_cache() -> None:
    with temp_dir() as root:
        plugin, _config, _logger = make_plugin(module)
        plugin.__dict__["_ctx"] = FakeCtx(FakeLogger(), data_dir=root)
        songs_dir = root / "songs"
        songs_dir.mkdir()
        lib.save_library(songs_dir / "songs.json", [song("雨爱", file_name="a.wav")])

        original = module._songs.load_library
        calls = {"n": 0}

        def counting(path):
            calls["n"] += 1
            return original(path)

        module._songs.load_library = counting
        try:
            first = plugin._load_songs()
            second = plugin._load_songs()
        finally:
            module._songs.load_library = original
        checker.equal("曲库缓存命中", calls["n"], 1)
        checker.check("两次返回内容一致", [item.name for item in first] == [item.name for item in second])


def test_auth_token_not_created_when_api_off() -> None:
    with temp_dir() as root:
        plugin, _config, _logger = make_plugin(module, api={"enabled": False})
        plugin.__dict__["_ctx"] = FakeCtx(FakeLogger(), data_dir=root)
        snapshot = plugin._status_snapshot("s1", "", "")
        checker.equal("API 关闭时 status 不显示口令", snapshot.api_token, "")
        checker.check("API 关闭时不会落盘口令", not (root / "api-token.txt").exists())


def test_send_voice_checks_result() -> None:
    plugin, _config, _logger = make_plugin(module)

    async def false_send(*_args, **_kwargs):
        return {"sent": False}

    plugin.ctx.send.hybrid = false_send
    delivered = asyncio.run(plugin._send_voice("s1", b"RIFFfake"))
    checker.check("宿主 sent=False 视为发送失败", delivered is False)


def test_failed_synthesis_consumes_trigger() -> None:
    plugin, _config, _logger = make_plugin(module, trigger={"mode": "voice_only"})
    plugin.__dict__["_ctx"] = FakeCtx(FakeLogger())

    async def boom(_text):
        raise RuntimeError("合成失败")

    plugin.__dict__["_synthesize_guarded"] = boom
    plugin._trigger_requests["s1"] = ("用语音", "任意", float("inf"))

    message = {"raw_message": [{"type": "text", "data": "你好"}], "session_id": "s1", "scope": "private"}
    asyncio.run(plugin.convert_outbound_text(message=message, stream_id="s1"))
    checker.check("失败回退文字也消费触发词", "s1" not in plugin._trigger_requests)


def test_addforce_removes_old_audio() -> None:
    with temp_dir() as root:
        plugin, _config, _logger = make_plugin(module, songs={"enabled": True})
        plugin.__dict__["_ctx"] = FakeCtx(FakeLogger(), data_dir=root)
        songs_dir = root / "songs"
        songs_dir.mkdir()
        old_file = "old-audio.wav"
        (songs_dir / old_file).write_bytes(b"old")
        lib.save_library(songs_dir / "songs.json", [song("雨爱", file_name=old_file, sid="s1")])

        pending_root = root / "pending"
        pending_root.mkdir()
        item = pending_mod.PendingItem(
            sha256="b" * 64,
            file="new-audio.wav",
            ext=".wav",
            duration_s=2.0,
            size=1024,
            session_id="s1",
            message_id="m1",
        )
        (pending_root / item.file).write_bytes(b"RIFF" + b"\x00" * 1024)

        class FakePool:
            root = pending_root

            def claim(self, **_kwargs):
                return item

            def discard(self, _item):
                return None

        plugin.__dict__["_pending_pool"] = lambda: FakePool()
        asyncio.run(plugin._sing_add_locked("s1", "雨爱", force=True, user_id="u1", group_id=""))

        files = sorted(path.name for path in songs_dir.glob("*.wav"))
        checker.equal("替换后只剩新音频", len(files), 1)
        checker.check("旧音频已删除", old_file not in files)
        saved = json.loads((songs_dir / "songs.json").read_text(encoding="utf-8"))
        checker.equal("曲库仍只有一首", len(saved), 1)
        checker.equal("歌曲 id 保持不变", saved[0]["id"], "s1")


def test_play_song_respects_session_off() -> None:
    plugin, _config, _logger = make_plugin(module, songs={"enabled": True})
    plugin.__dict__["_ctx"] = FakeCtx(FakeLogger())
    plugin._session_switch["s1"] = False
    plugin.__dict__["_load_songs"] = lambda: [song("雨爱", file_name="a.wav", sid="s1")]

    result = asyncio.run(plugin.play_song(stream_id="s1", name="雨爱"))
    checker.check("play_song 遵守 /voice off", result["success"] is False and "关闭" in result["content"])


def test_download_queue_counts_against_total_timeout() -> None:
    plugin, _config, _logger = make_plugin(module)
    plugin.__dict__["_ctx"] = FakeCtx(FakeLogger())
    # 配置下限是 3s；这里直接改字段值，只验证“排队时间算进总预算”，不真等 3 秒。
    plugin.config.songs.__dict__["download_timeout_seconds"] = 0.05
    called = {"once": False}

    async def scenario() -> bytes:
        slots = plugin._media_slots
        await slots.acquire()
        await slots.acquire()

        async def fake_once(*_args, **_kwargs):
            called["once"] = True
            return b"audio"

        plugin.__dict__["_download_media_once"] = fake_once
        try:
            return await plugin._download_media("https://example.com/a.mp3")
        finally:
            slots.release()
            slots.release()

    data = asyncio.run(scenario())
    checker.check("等信号量也会被总超时取消", data == b"")
    checker.check("超时后不再发起下载", called["once"] is False)


def test_config_update_resets_derived_state() -> None:
    plugin, _config, _logger = make_plugin(module)
    plugin.__dict__["_ctx"] = FakeCtx(FakeLogger())
    plugin._mention_names = ["旧称呼"]
    plugin._mention_names_loaded = True
    plugin._filter_ids = (frozenset({"1"}), frozenset({"2"}))
    asyncio.run(plugin.on_config_update(module.CONFIG_RELOAD_SCOPE_SELF, {}, "0.8.1"))
    checker.check("热更新后重读称呼", plugin._mention_names_loaded is False)
    checker.check("热更新后重算放行名单", plugin._filter_ids is None)


def test_semaphore_rebind_no_over_release() -> None:
    plugin, _config, _logger = make_plugin(module, mimo={"max_concurrent": 1})
    plugin.__dict__["_ctx"] = FakeCtx(FakeLogger())

    async def scenario() -> None:
        old = plugin._synthesis_slots
        gate = asyncio.Event()

        async def fake_once(_text, _timeout, _attempt):
            await gate.wait()
            return b"audio"

        plugin.__dict__["_synthesize_once"] = fake_once
        task = asyncio.create_task(plugin._synthesize_guarded("你好"))
        await asyncio.sleep(0)
        checker.check("旧信号量已被占用", old.locked())
        await plugin.on_config_update(module.CONFIG_RELOAD_SCOPE_SELF, {}, "0.8.1")
        gate.set()
        await task
        checker.check("旧信号量释放回自己", not old.locked())
        checker.check("新信号量没有被多释放", plugin._synthesis_slots._value == 1)

    asyncio.run(scenario())


def test_pick_file_id_sender_filter() -> None:
    # 历史里同时有别人的同名文件：只能认领发送者自己的那条。
    plugin_cls = module.MiMoVoicePlugin
    history = {
        "messages": [
            {"user_id": 111, "message": [{"type": "file", "data": {"file": "x.mp3", "file_size": "10", "file_id": "victim"}}]},
            {"user_id": 222, "message": [{"type": "file", "data": {"file": "x.mp3", "file_size": "10", "file_id": "mine"}}]},
        ]
    }
    checker.equal("按发送者过滤历史文件", plugin_cls._pick_file_id(history, name="x.mp3", size=10, user_id="222"), "mine")
    sender_only = {
        "messages": [
            {"sender": {"user_id": 222}, "message": [{"type": "file", "data": {"file": "x.mp3", "file_size": "10", "file_id": "s1"}}]}
        ]
    }
    checker.equal("sender.user_id 兜底", plugin_cls._pick_file_id(sender_only, name="x.mp3", size=10, user_id="222"), "s1")
    anonymous = {
        "messages": [{"message": [{"type": "file", "data": {"file": "x.mp3", "file_size": "10", "file_id": "anon"}}]}]
    }
    checker.equal(
        "缺发送者信息不认领",
        plugin_cls._pick_file_id(anonymous, name="x.mp3", size=10, user_id="222"),
        "",
    )


def test_api_token_non_ascii() -> None:
    with temp_dir() as root:
        plugin, _config, _logger = make_plugin(
            module, api={"token": "口令-中文", "auth_enabled": True, "rate_limit_seconds": 0.0}
        )
        plugin.__dict__["_ctx"] = FakeCtx(FakeLogger(), data_dir=root)

        async def fake_synth(_text: str) -> bytes:
            return b"RIFF" + b"\x00" * 64

        plugin.__dict__["_synthesize_guarded"] = fake_synth
        plugin.__dict__["_postprocess"] = lambda data: data
        ok = asyncio.run(plugin.handle_voice_say(text="你好", token="口令-中文"))
        checker.check("非 ASCII 口令不再抛 TypeError", ok.get("success") is True, str(ok))
        bad = asyncio.run(plugin.handle_voice_say(text="你好", token="错误口令"))
        checker.equal("非 ASCII 口令错误仍按 auth_failed 拒绝", bad.get("code"), "auth_failed")


def test_intent_blank_lines_disable() -> None:
    for raw in ([""], ["  ", ""], "  "):
        patterns, warnings = intent.compile_patterns(raw)
        checker.check(f"空白行视为关闭 {raw!r}", patterns == [] and warnings == [], f"{patterns} {warnings}")


def test_song_cache_copy_isolation() -> None:
    with temp_dir() as root:
        plugin, _config, _logger = make_plugin(module)
        plugin.__dict__["_ctx"] = FakeCtx(FakeLogger(), data_dir=root)
        songs_dir = root / "songs"
        songs_dir.mkdir()
        seeded = song("雨爱")
        seeded.aliases = ["小雨"]
        lib.save_library(songs_dir / "songs.json", [seeded])
        first = plugin._load_songs()
        first[0].aliases.append("污染")
        second = plugin._load_songs()
        checker.check("调用方就地改列表不污染缓存", "污染" not in second[0].aliases, str(second[0].aliases))


def test_scheduler_reload_skips_catch_up() -> None:
    plugin, _config, _logger = make_plugin(module)
    plugin.__dict__["_ctx"] = FakeCtx(FakeLogger())
    ticks: list[float] = []

    async def record(_moment):
        ticks.append(1.0)

    plugin.__dict__["_scheduler_tick"] = record

    async def scenario() -> None:
        task = asyncio.create_task(plugin._scheduler_loop(catch_up=False))
        await asyncio.sleep(0)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    checker.equal("热更新重建循环不补跑当前分钟", len(ticks), 0)


def test_media_url_bad_url() -> None:
    plugin, _config, _logger = make_plugin(module)
    problem = asyncio.run(plugin._media_url_problem("http://[abc/x.mp3", text_source=False))
    checker.equal("坏 URL 只跳过该链接", problem, "bad-url")


def test_download_timeout_clamped_for_old_config() -> None:
    # 1.0 把上限收到 25 秒；老配置里的 60 秒必须夹值 + 告警，而不是整份配置校验失败。
    config_mod.drain_config_warnings()
    cfg = config_mod.MiMoVoiceConfig(songs={"download_timeout_seconds": 60})
    checker.equal("旧配置 60 秒夹到 25", float(cfg.songs.download_timeout_seconds), 25.0)
    warnings = config_mod.drain_config_warnings()
    checker.check(
        "夹值有告警",
        any("download_timeout" in item and "25" in item for item in warnings),
        str(warnings),
    )


def main() -> int:
    test_song_library_rules()
    test_text_url()
    test_intent_empty_disables()
    test_private_host_legacy_ipv4()
    test_pending_index_guard()
    test_pending_concurrent_put()
    test_load_songs_cache()
    test_auth_token_not_created_when_api_off()
    test_send_voice_checks_result()
    test_failed_synthesis_consumes_trigger()
    test_addforce_removes_old_audio()
    test_play_song_respects_session_off()
    test_download_queue_counts_against_total_timeout()
    test_config_update_resets_derived_state()
    test_semaphore_rebind_no_over_release()
    test_pick_file_id_sender_filter()
    test_api_token_non_ascii()
    test_intent_blank_lines_disable()
    test_song_cache_copy_isolation()
    test_scheduler_reload_skips_catch_up()
    test_media_url_bad_url()
    test_download_timeout_clamped_for_old_config()
    return checker.report()


if __name__ == "__main__":
    sys.exit(main())
