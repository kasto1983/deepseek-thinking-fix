"""
Hermes Plugin: DeepSeek Thinking Fix v2.0
==========================================
Drop-in fix for DeepSeek V4 Flash/Pro thinking mode 400 error.

Installation:
    mkdir -p ~/.hermes/plugins/deepseek-thinking-fix
    cp -r * ~/.hermes/plugins/deepseek-thinking-fix/
    # Then enable in config.yaml:
    # plugins:
    #   enabled:
    #     - deepseek-thinking-fix

原理对照 OpenClaw v2026.4.24+ 的修复方式：
    OpenClaw 在 DeepSeek provider 插件的 onBeforeSend 钩子中
    统一 backfill reasoning_content。本方案在 Hermes 中实现等效架构。
"""

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger("plugin.deepseek_fix")

# ─────── 从 core 包导入 ───────
from .core.sanitizer import MessageSanitizer
from .core.persistence import PersistenceSanitizer
from .core.controller import ThinkingControllerProxy


# ─────── Hermes 插件注册入口 ───────

_original_send_to_api = None
_original_serialize = None
_original_deserialize = None


def register(ctx):
    """
    Hermes 插件注册函数。
    安装所有 hooks 和 tools。
    """
    logger.info("🧠 DeepSeek Thinking Fix v2.0 loading...")
    
    # 注册 hooks
    ctx.register_hook("before_api_call", before_api_call_hook)
    ctx.register_hook("after_session_load", after_session_load_hook)
    ctx.register_hook("before_session_store", before_session_store_hook)
    
    # 注册 tools
    ctx.register_tool(
        name="deepseek_fix_status",
        description="Check DeepSeek Thinking Fix plugin status and stats",
        handler=handle_status,
        schema={
            "type": "object",
            "properties": {},
        }
    )
    
    ctx.register_tool(
        name="deepseek_fix_migrate",
        description="Migrate existing Hermes session DB to fix corrupted reasoning_content fields",
        handler=handle_migrate,
        schema={
            "type": "object",
            "properties": {
                "db_path": {
                    "type": "string",
                    "description": "Path to Hermes session database (leave empty for auto-detect)",
                }
            },
        }
    )
    
    logger.info("✅ DeepSeek Thinking Fix v2.0 loaded successfully")


# ─────── Hooks ───────


def before_api_call_hook(ctx, messages: List[Dict], provider: str, model: str, thinking: bool, **kwargs) -> Dict:
    """
    ⭐ 核心 hook：在所有 API 调用前清洗消息。
    
    对应 OpenClaw 的 provider.onBeforeSend 生命周期。
    解决 #14933, #15353, #16137, #17400 等全部 9 条断裂路径。
    
    Args:
        messages: 要发送的消息列表
        provider: 提供商名称 (deepseek, openai, anthropic...)
        model: 模型 ID
        thinking: 是否启用 thinking mode
    
    Returns:
        清洗后的消息和请求参数
    """
    sanitizer = MessageSanitizer(provider, model, thinking)
    clean_messages = sanitizer.sanitize_for_api(messages)
    
    # 处理 thinking 参数（#15700: 必须显式传 disabled）
    params = dict(kwargs)
    if thinking is False:
        params["thinking"] = {"type": "disabled"}
    
    return {
        "messages": clean_messages,
        **params,
    }


def after_session_load_hook(ctx, messages: List[Dict]) -> List[Dict]:
    """
    会话加载后 hook：修复 reasoning_content 字段。
    解决 #16844, #17825 — 持久化时字段名不一致导致加载后 RC 丢失。
    """
    return [PersistenceSanitizer.deserialize(m) for m in messages]


def before_session_store_hook(ctx, messages: List[Dict]) -> List[Dict]:
    """
    会话存储前 hook：同时保留 reasoning 和 reasoning_content。
    解决 #16844 — 确保下次加载时不会丢失 RC。
    """
    return [PersistenceSanitizer.serialize(m) for m in messages]


# ─────── Tools ───────


def handle_status(ctx) -> str:
    """查看插件状态"""
    from .core.sanitizer import THINKING_PROVIDERS
    
    lines = [
        "🧠 DeepSeek Thinking Fix v2.0 — Status",
        "═══════════════════════════════════",
        f"  Monitored providers: {', '.join(THINKING_PROVIDERS)}",
        f"  Debug mode: {__debug__}",
        "",
        "  ✅ Hooks installed:",
        "    • before_api_call — backfill reasoning_content",
        "    • after_session_load — restore reasoning_content",
        "    • before_session_store — preserve reasoning_content",
        "",
        "  ✅ Tools registered:",
        "    • /deepseek_fix_status — this screen",
        "    • /deepseek_fix_migrate — repair corrupted DB",
        "",
        "  Covered issues:",
        "    #14933, #15353, #16137, #15741 — tool-call + plain assistant",
        "    #17400 — intermittent failure (deep-copy protection)",
        "    #15213 — cron/auxiliary paths",
        "    #16844, #17825 — session persistence",
        "    #15748 — cross-provider field cleanup",
        "    #17052 — stale reasoning prevention",
        "    #15700 — explicit thinking:disabled",
        "    #17212 — direct API thinking control",
    ]
    return "\n".join(lines)


def handle_migrate(ctx, db_path: str = "") -> str:
    """修复已损坏的 session 数据库"""
    import os
    
    if not db_path:
        # 自动检测 DB 路径
        candidates = [
            os.path.expanduser("~/.hermes/data/hermes.db"),
            os.path.expanduser("~/.hermes/hermes.db"),
            "./hermes.db",
            "./data/hermes.db",
        ]
        for p in candidates:
            if os.path.exists(p):
                db_path = p
                break
    
    if not db_path or not os.path.exists(db_path):
        return "❌ 未找到 Hermes session 数据库。请提供 db_path 参数。"
    
    fixed = PersistenceSanitizer.migrate_database(db_path)
    return f"✅ 数据库迁移完成：扫描并修复了 {fixed} 条消息。"


# ─────── 独立使用入口（不通过插件系统）───────

def auto_patch():
    """
    独立使用入口：直接 monkey-patch Hermes 内部函数。
    
    用于：
    1. 不想装完整插件的用户
    2. 插件系统不可用时
    3. 快速测试
    
    用法：
        from deepseek_thinking_fix import auto_patch
        auto_patch()
    """
    logger.warning(
        "auto_patch() 是备用方案。"
        "推荐通过 Hermes 插件系统安装以获得完整支持。"
    )
    
    from .core.patcher import enable
    enable()
