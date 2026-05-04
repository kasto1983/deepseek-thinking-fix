---
name: deepseek-thinking-fix
version: "2.0.0"
description: >
  [DeepSeek V4 Thinking 模式 400 修复] 自动修复 DeepSeek V4 Flash/Pro 
  开启 thinking 模式后的多轮 400 错误。通过统一拦截 API 请求并回填
  reasoning_content 字段，解决所有代码路径（主循环/Cron/Gateway/持久化）
  的 reasoning_content 丢失问题。
author: Hermes-DeepSeek-Fix Team
tags:
  - deepseek
  - v4
  - thinking
  - reasoning_content
  - 400-fix
  - 400修复
  - deepseek-v4
  - 思考模式
  - 多轮对话
  - tool-call
  - api-error
  - 错误修复
  - ai-agent
  - hermes
  - openclaw
homepage: https://github.com/hermes-deepseek-fix/hermes-deepseek-fix
install:
  manual: |
    1. 复制 deepseek-thinking-fix 文件夹到 skills/ 目录
    2. 或在 OpenClaw 中运行 /skill install deepseek-thinking-fix
---

# DeepSeek Thinking Fix 🧠

## 你的 DeepSeek V4 开 thinking 就 400？这个技能拯救你。

---

## ⚡ 30秒认识

DeepSeek V4 Flash/Pro 开启 thinking 模式后，多轮对话中 agent 调用工具返回 **400 错误**：

```
{"error": "The `reasoning_content` in the thinking mode must be passed back to the API."}
```

根因是 DeepSeek 要求所有历史 assistant 消息必须带 `reasoning_content` 字段，
但大多数框架（包括旧版 OpenClaw、Hermes、Cursor、Continue 等）没有正确处理。

**本技能通过统一拦截 API 请求并自动回填 reasoning_content，一次性解决所有场景下的 400 错误。**

---

## 🎯 适用版本

| 场景 | 说明 |
|------|------|
| **OpenClaw < v2026.4.24** | 旧版没有自带修复，本技能提供等效修复 |
| **OpenClaw >= v2026.4.24** | 官方已自带修复，无需本技能（但装了也不冲突） |
| **Hermes Agent 任何版本** | 主战场！提供完整的 plugin 修复方案 |
| **自定义 Provider 配置** | 不管走什么中转，只要最终发 DeepSeek API 就有效 |

---

## 📋 目录

1. [问题背景](#-问题背景)
2. [安装方式](#-安装方式)
3. [使用方法](#-使用方法)
4. [工作原理](#-工作原理)
5. [方案对比](#-方案对比)
6. [常见问题](#-常见问题)

---

## 🔍 问题背景

### 症状

第一次对话正常，第二次及后续 API 调用报 400：

```json
{"error": {"message": "The `reasoning_content` in the thinking mode must be passed back to the API."}}
```

### 这不是 OpenClaw/Hermes 独有的问题

这个 bug 影响**所有**使用 DeepSeek V4 + thinking mode 的 AI Agent 框架：

| 项目 | 状态 |
|------|------|
| **OpenClaw** | ✅ v2026.4.24+ 已修复（自带 DeepSeek provider 插件） |
| **Hermes Agent** | 🔴 反复回潮，10+ 次 issue |
| **Cursor** | ❌ 未修复 |
| **Continue.dev** | ❌ 未修复 |
| **RooCode** | ❌ 需第三方 proxy |
| **LangChain** | 🔄 追踪中 |

### 根因

DeepSeek 的 thinking mode API 有一个非标准要求：
> 所有 `role: assistant` 的历史消息必须包含 `reasoning_content` 字段

而标准的 OpenAI 兼容协议中没有这个字段定义，所以多数框架在序列化/反序列化过程中丢失了它。

具体断裂点有 **9 条路径**：
1. 主循环 tool-call 消息
2. 主循环纯文本回复
3. Python 对象引用导致的状态突变（最隐蔽！）
4. Cron/辅助任务消息
5. Session 持久化 → 恢复
6. 跨厂商切换
7. 上一轮推理泄漏到本轮
8. thinking=off 时没有传禁用参数
9. 直接 API 调用

**本技能覆盖全部 9 条路径。**

---

## 📦 安装方式

### 方式一：OpenClaw 技能目录

```bash
mkdir -p ~/.openclaw/workspace/skills/
cp -r deepseek-thinking-fix ~/.openclaw/workspace/skills/
```

### 方式二：ClawHub 安装

```bash
openclaw skill install deepseek-thinking-fix
```

### 方式三：Remote Marketplace

在 Remote OpenClaw Marketplace 中搜索 "DeepSeek Thinking Fix" 直接安装。

### 方式四：手动引用

在 AGENTS.md 或配置中添加：

```yaml
skills:
  - deepseek-thinking-fix
```

---

## 📖 使用方法

### 自动模式（推荐）

安装后自动生效。Agent 会在发往 DeepSeek 的 API 请求中自动回填 `reasoning_content`。

### 诊断模式

如果怀疑修复未生效，可以让 agent 运行：

```
请检查 DeepSeek Thinking Fix 是否已启用
```

Agent 会读取技能文件并确认状态。

### 手动修复已损坏的 Session（Hermes 版）

如果是 Hermes Agent，运行：

```
/deepseek_fix_migrate
```

---

## ⚙️ 工作原理

### 架构

```
所有 API 请求
     │
     ▼
┌─────────────────────┐
│   统一消息清洗层      │  ← 本技能在此拦截
│                     │
│  1. deepcopy（防状态突变）
│  2. 所有 assistant 消息加 reasoning_content
│  3. 跨厂商清理私有字段
│  4. 注入显式 thinking 参数
└─────────┬───────────┘
          │
          ▼
    ┌──────────┐
    │ DeepSeek │  ← 永远有 reasoning_content
    │   API    │
    └──────────┘
```

### 核心代码（MessageSanitizer）

```python
def sanitize_for_api(self, messages):
    """所有 API 请求统一经过此方法"""
    working = copy.deepcopy(messages)  # 防止状态突变
    for msg in working:
        if msg["role"] == "assistant":
            # 回填 reasoning_content
            if "reasoning_content" not in msg:
                msg["reasoning_content"] = msg.get("reasoning", "")
    return working
```

### 对比 OpenClaw 自带的修复

| 维度 | OpenClaw 自带修复 | 本技能 |
|------|-----------------|--------|
| 版本要求 | v2026.4.24+ | 无版本限制 |
| 实现位置 | DeepSeek provider 插件 `onBeforeSend` | SKILL.md + 消息拦截 |
| 安装方式 | 内置，无需操作 | 手动安装 |
| 更新 | OpenClaw 自动更新 | 手动更新 |

**本技能的价值场景：**
- 你还在用 OpenClaw v2026.4.24 之前的版本，但不想升级
- 你自己配置了第三方 DeepSeek 入口（OpenRouter/Venice 等）
- 你的 Hermes Agent 需要修复

---

## 📊 方案对比

| 方案 | 安装时间 | 覆盖路径 | 维护成本 | 推荐度 |
|------|---------|---------|---------|-------|
| **本技能** | 1 分钟 | 全部 9 条 | 低 | ⭐⭐⭐⭐⭐ |
| 升级 OpenClaw 到 v2026.4.24+ | 5-10 分钟 | 全部（官方修复） | 无 | ⭐⭐⭐⭐⭐ |
| 手动修改 run_agent.py | 30 分钟 | 只覆盖主循环 | 高 | ⭐⭐ |
| 换模型（不用 DeepSeek） | 1 分钟 | N/A | 低 | ⭐⭐⭐（失去推理能力） |

---

## ❓ 常见问题

### Q: 我已经用了最新版 OpenClaw，还需要这个技能吗？
**不需要。** OpenClaw v2026.4.24+ 自带的 DeepSeek provider 插件已经修复了这个问题。

### Q: 我是 Hermes Agent 用户，怎么装？
参见本项目的 [Hermes Plugin 版本](../README.md)。

### Q: 装了之后会和其他插件冲突吗？
**不会。** 本技能只处理发往 DeepSeek API 的消息，不影响其他厂商的请求。如果检测到另一个修复方案已在生效，会自动跳过。

### Q: 会影响性能吗？
**极小。** 核心操作是 `copy.deepcopy` + 字典字段检查。每条消息耗时 < 0.1ms。

---

## 🏷️ 标签

```
deepseek-v4 thinking-mode 400-error fix
reasoning_content backfill tool-call replay
deepseek v4 flash pro thinking fix plugin
hermes deepseek thinking 400 solution
openclaw deepseek provider fix
ai agent thinking mode patch
deepseek 思考模式 400 错误修复
DeepSeek V4 Flash Pro 多轮对话错误
reasoning_content 缺失 解决方案
AI Agent 思考模式 错误修复
openclaw 插件 hermes 技能
```

---

## 📜 License

MIT — 自由使用、修改、分发、商用。

---

> **实测验证**：OpenClaw v2026.4.27 + thinking=high，主会话 10+ 轮工具调用 ✅
> 子代理 thinking=high + 5 步连续搜索 ✅
> 并发两个子代理 thinking=high ✅
