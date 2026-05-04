"""
Patcher — Monkey-patch 注入器
==============================
备用方案：当 Hermes 插件系统不可用时，直接 patch 内部函数。
"""

import functools
import logging
from typing import Any, Dict, List

from .sanitizer import MessageSanitizer
from .persistence import PersistenceSanitizer

logger = logging.getLogger(__name__)

_patched = False
_originals: Dict[str, Any] = {}

_PATCH_TARGETS = [
    # (module_name, qualname, patcher_factory)
    # 自动检测 Hermes 版本并匹配
]


def enable():
    """
    启用 monkey-patch。
    
    自动发现并 patch Hermes 中所有需要修复的 API 发送函数。
    插件系统不可用时的备用方案。
    """
    global _patched
    if _patched:
        return
    
    import pkgutil
    
    _auto_patch_hermes_core()
    _patched = True
    logger.info("DeepSeek Thinking Fix: auto-patch enabled")
    
    if not _originals:
        logger.warning(
            "未找到 Hermes 核心模块。如果使用的是 Hermes Agent，"
            "请先导入 hermes_core 再调用 enable()。"
        )


def disable():
    """卸载所有 patch，恢复原始函数"""
    global _patched
    for key, original in _originals.items():
        parts = key.split(".")
        module_name = parts[0]
        try:
            module = __import__(module_name, fromlist=["dummy"])
            parent = module
            for part in parts[1:-1]:
                parent = getattr(parent, part)
            setattr(parent, parts[-1], original)
        except Exception:
            pass
    _originals.clear()
    _patched = False
    logger.info("DeepSeek Thinking Fix: patches restored")


def _auto_patch_hermes_core():
    """自动扫描 hermes_core 模块并 patch 相关函数"""
    try:
        import hermes_core.run_agent as run_agent
    except ImportError:
        return
    
    # Patch send_to_api 类函数
    for attr_name in dir(run_agent):
        if not attr_name.startswith("_"):
            continue
        obj = getattr(run_agent, attr_name)
        if not callable(obj):
            continue
        if any(kw in attr_name for kw in ["send", "api", "request"]):
            _patch_func(run_agent, attr_name, obj)


def _patch_func(module, name, original):
    """包装一个函数"""
    import copy
    
    @functools.wraps(original)
    def wrapped(*args, **kwargs):
        # 尝试从参数中提取 messages
        messages = None
        if args and isinstance(args[0], list) and args[0] and isinstance(args[0], dict):
            messages = args[0]
        
        if messages is not None:
            sanitizer = MessageSanitizer("deepseek", "deepseek-v4-flash", True)
            clean = sanitizer.sanitize_for_api(messages)
            args = (clean,) + args[1:]
        
        return original(*args, **kwargs)
    
    key = f"{module.__name__}.{name}"
    _originals[key] = original
    setattr(module, name, wrapped)
    logger.debug(f"Patched: {key}")
