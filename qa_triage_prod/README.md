# 生产级 QA 排查与提单 Agent 实战项目

目标：帮助不熟悉业务代码细节的 QA 同学，在测试遇到报错/异常时，通过 **只读查日志 + 查代码 + 查配置** 自动定位根因，区分「代码缺陷」与「测试数据/环境配置/外部依赖问题」，并输出结构化高质量 Bug 报告。

## 生产级 7 模块课程地图（持续在本目录迭代）

- **Module 1（已完成）**：强类型契约与工具工程化
  - Pydantic 工具入参校验 + 自动 JSON Schema 生成 (`app/schemas.py`)
  - 路径防穿越只读工具 + 输出截断保护 (`app/tools/readonly_tools.py`)
  - Tenacity 指数退避重试 + 超时 + Token 统计 (`app/llm/resilient_client.py`)
  - 强制结构化 `BugTriageReport` JSON 输出 + 自愈校验 (`app/agent.py`)
  - 单元测试 (`tests/test_module1_tools.py`)
- **Module 2（下一课）**：显式状态机（LangGraph）、SQLite 断点续跑 + **人工确认提单（Human-in-the-loop）**
- **Module 3**：长期记忆 + Hybrid RAG（检索历史 Bug 单 / 接口文档 / 业务规则）
- **Module 4**：安全护栏（日志 Token/手机号 PII 脱敏 + Indirect Prompt Injection 防御）
- **Module 5**：全链路 Trace 可观测性、流式 SSE 输出与单次排查成本熔断
- **Module 6**：Golden Dataset 自动化评测体系（Evals）与回归门禁
- **Module 7**：FastAPI 异步服务化 + Docker 容器化部署

## 快速运行（Module 1）

```bash
cd ~/agent-learning/qa_triage_prod
source ../.venv/bin/activate

# 1. 运行单元测试（离线，不消耗 Token）
pytest -v

# 2. 运行 3 个预设 QA 排查场景
python run_triage.py --case 1   # 场景 1：优惠券下单 500（真实代码 Bug）
python run_triage.py --case 2   # 场景 2：测试商户支付失败（测试环境配置问题）
python run_triage.py --case 3   # 场景 3：下单库存超卖/超时（外部依赖超时）

# 3. 自定义提问
python run_triage.py --query "下单时提示无效优惠券怎么回事？"
```
