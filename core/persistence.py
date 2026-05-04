"""
PersistenceSanitizer — 持久化层修复
====================================
专用与 Hermes SQLite 存储/加载的 reasoning 字段一致性。
"""

import json
import logging
import sqlite3
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


class PersistenceSanitizer:
    """
    持久化消息清洗器。
    
    ═══════════════════════════════════════
    解决的问题：#16844
    ═══════════════════════════════════════
    
    Hermes 的 SQLite 持久化层在序列化时把 reasoning_content 
    映射成了内部字段 reasoning，但反序列化时没有映射回去。
    
    结果：
      存储前: {"reasoning_content": "思考..."}
      存储后: {"reasoning": "思考..."}  ← 字段名变了！
      加载后: {"reasoning": "思考..."}  ← 没改回来！
      发送时: reasoning_content 丢失 → 400！
    
    修复：存储时同时保留两个字段名，加载时补全缺失的字段。
    ═══════════════════════════════════════
    """
    
    @staticmethod
    def serialize(msg: Dict) -> Dict:
        """
        序列化：同时保留 reasoning 和 reasoning_content。
        
        保证加载后无论读哪个字段都能拿到值。
        """
        if msg.get("role") == "assistant":
            rc = msg.get("reasoning_content") or msg.get("reasoning")
            return {**msg, "reasoning": rc, "reasoning_content": rc}
        return msg
    
    @staticmethod
    def deserialize(msg: Dict) -> Dict:
        """
        反序列化：如果只有 reasoning 没有 reasoning_content → 补上。
        """
        if msg.get("role") == "assistant" and not msg.get("reasoning_content"):
            return {**msg, "reasoning_content": msg.get("reasoning", "")}
        return msg
    
    @staticmethod
    def migrate_database(db_path: str) -> int:
        """
        数据迁移：修复已损坏的 session 数据库。
        
        扫描所有缺少 reasoning_content 的 assistant 消息并补上。
        
        Args:
            db_path: Hermes SQLite 数据库路径
            
        Returns:
            修复的消息数量
        """
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        try:
            cursor.execute(
                "SELECT id, messages FROM sessions WHERE messages LIKE '%reasoning%'"
            )
        except sqlite3.OperationalError:
            logger.warning(f"数据库 {db_path} 中没有 sessions 表或 reasoning 字段")
            conn.close()
            return 0
        
        fixed = 0
        for row_id, raw in cursor.fetchall():
            try:
                msgs = json.loads(raw)
                changed = False
                for m in msgs:
                    if (m.get("role") == "assistant"
                        and m.get("reasoning")
                        and not m.get("reasoning_content")):
                        m["reasoning_content"] = m["reasoning"]
                        changed = True
                        fixed += 1
                if changed:
                    cursor.execute(
                        "UPDATE sessions SET messages = ? WHERE id = ?",
                        (json.dumps(msgs), row_id)
                    )
            except (json.JSONDecodeError, Exception) as e:
                logger.warning(f"迁移失败 session {row_id}: {e}")
        
        conn.commit()
        conn.close()
        logger.info(f"数据库迁移完成：修复了 {fixed} 条消息")
        return fixed
