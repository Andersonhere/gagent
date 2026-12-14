"""Module 1 命令行入口：运行 QA 排查与结构化提单演示。"""

import argparse
from app.agent import QATriageAgent
from app.config import load_settings
from app.schemas import BugTriageReport

PRESET_CASES = {
    "1": "我在测试下单接口，使用优惠券 VIP_85 下单时页面一直报 500 系统异常，trace_id 是 req-20261214-1001，帮我看看是啥问题怎么提单？",
    "2": "测试商户 mch_test_09 发起支付总是失败，trace_id 是 req-20261214-1002，开发是不是把支付接口写挂了？",
    "3": "刚刚下单 SKU_999 超时了，trace_id=req-20261214-1003，帮我查下卡在哪里。",
}


def print_report(report: BugTriageReport) -> None:
    print("\n" + "=" * 60)
    print(f"标题：{report.title}")
    print(f"分类：{report.category} | 是否代码Bug：{report.is_code_bug} | 严重度：{report.severity}")
    print(f"摘要：{report.summary}")
    print("\n[关键日志证据]")
    for line in report.evidence_logs:
        print(f"  - {line}")
    print("\n[定位代码/配置]")
    for loc in report.code_locations:
        print(f"  - {loc.file_path} ({loc.symbol} L{loc.line_range}): {loc.explanation}")
    print(f"\n[根因分析]\n  {report.root_cause}")
    print("\n[复现步骤]")
    for i, step in enumerate(report.reproduction_steps, 1):
        print(f"  {i}. {step}")
    print(f"\n[下一步建议/指派]\n  {report.suggested_owner_or_next_action}")
    print("=" * 60)


def main() -> None:
    parser = argparse.ArgumentParser(description="QA 排查 Agent（Module 1 生产骨架）")
    parser.add_argument("--case", choices=["1", "2", "3"], help="运行预设 QA 场景（1=代码Bug, 2=测试配置问题, 3=下游超时）")
    parser.add_argument("--query", help="自定义 QA 问题描述")
    args = parser.parse_args()

    settings = load_settings()
    agent = QATriageAgent(settings)

    if args.case:
        question = PRESET_CASES[args.case]
    elif args.query:
        question = args.query
    else:
        question = input("请输入 QA 遇到的问题描述（建议附带接口/参数/trace_id）:\n> ").strip()

    print(f"QA 问题：{question}")
    report, usage = agent.investigate(question, verbose=True)
    print_report(report)
    print(
        f"\n[统计] LLM 调用次数={usage.llm_calls}, "
        f"Prompt Tokens={usage.prompt_tokens}, Completion Tokens={usage.completion_tokens}, "
        f"总计={usage.total_tokens}"
    )


if __name__ == "__main__":
    main()
