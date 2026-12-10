"""原子写文件的小工具。

索引类文件（``songs.json`` / ``pending/index.json`` / 参考音频缓存）都是"读改写"，
直接写目标文件会在进程崩溃或并发写入时留下半截内容。这里统一成：

1. 在同目录用唯一临时名写入（``mkstemp``，并发不会互相踩）；
2. ``os.replace`` 原子替换目标；
3. Windows 上目标被杀毒/索引服务短暂占用时重试几次。

失败时抛出最后一次 ``OSError``，由调用方决定是告警还是回退。
"""

from __future__ import annotations

import contextlib
import os
import tempfile
import time
from pathlib import Path

__all__ = ["atomic_write_bytes", "atomic_write_text"]


def atomic_write_bytes(path: Path, data: bytes, *, retries: int = 3, delay: float = 0.05) -> None:
    """把 ``data`` 原子写到 ``path``；目录不存在时自动创建。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    last_error: OSError | None = None
    for attempt in range(max(1, int(retries))):
        fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
        temp = Path(temp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
            os.replace(temp, target)
            return
        except OSError as exc:
            last_error = exc
            with contextlib.suppress(OSError):
                temp.unlink()
            if attempt + 1 < retries:
                time.sleep(delay)
    raise last_error or OSError(f"无法写入 {target}")


def atomic_write_text(path: Path, text: str, *, encoding: str = "utf-8", retries: int = 3) -> None:
    """``atomic_write_bytes`` 的文本版。"""
    atomic_write_bytes(path, text.encode(encoding), retries=retries)
