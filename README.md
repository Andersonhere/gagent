# AI Agent 入门与生产级实战（DeepSeek + Pure Python + LangGraph）

本仓库记录从零理解 Agent 原理到构建生产级「QA 智能排查与提单 Agent」的完整实战代码。

## 目录结构

### 一、基础原理篇（第 1–3 课）
- `llm_client.py`：DeepSeek (OpenAI 兼容) 客户端封装
- `tools_common.py`：公共工具（时间查询 + AST 安全计算器）
- `01_hello_llm.py`：第 1 课 —— 大模型基础调用与 `messages` 多轮上下文记忆
- `02_tool_calling.py`：第 2 课 —— Function Calling 工具调用协议
- `03_react_agent.py`：第 3 课 —— 手写 ReAct `while` 循环与沙箱文件工具

### 二、生产实战篇（`qa_triage_prod/`）
面向 QA 团队的 **「知识检索 + 代码/日志排查 + 人工审批自动提单 Agent」**：
- **Module 1**：Pydantic 强类型工具入参/结构化报告校验、只读安全边界、`tenacity` 重试容错
- **Module 2**：LangGraph 显式状态机、SQLite Checkpointer 跨进程断点恢复、Human-in-the-Loop 审批写入工单库

详细运行方式见 [qa_triage_prod/README.md](qa_triage_prod/README.md)。

## 快速开始

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# 在 .env 中填入你的 DEEPSEEK_API_KEY
```
