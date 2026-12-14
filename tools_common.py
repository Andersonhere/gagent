"""公共基础工具函数：供第 2 课和第 3 课复用。"""

import ast
import operator
from datetime import datetime

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
}


def _eval_ast(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval_ast(node.left), _eval_ast(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval_ast(node.operand))
    raise ValueError("不支持的表达式")


def get_current_time() -> str:
    """获取当前系统时间。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def calculate(expression: str) -> str:
    """安全计算数学表达式（支持 + - * / **）。"""
    tree = ast.parse(expression, mode="eval")
    result = _eval_ast(tree.body)
    return str(int(result) if result.is_integer() else round(result, 6))
