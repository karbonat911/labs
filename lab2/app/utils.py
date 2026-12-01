import ast


def parse_literal_value(expr: str):
    """Безопасный разбор Python-литералов без выполнения произвольного кода."""
    try:
        return ast.literal_eval(expr)
    except (ValueError, SyntaxError) as exc:
        raise ValueError(f"Некорректное выражение: {exc}") from exc
