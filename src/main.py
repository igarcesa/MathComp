# main.py

import sys
from pathlib import Path

from lark import Lark
from lark.exceptions import UnexpectedInput
from rich.console import Console
from rich.table import Table

from .ast_printer import format_ast
from .codegen import CodegenError
from .metrics import print_backend_report
from .optimizer import DifferentiationError
from .parser import parse
from .semant import SemanticAnalyzer
from .stack_vm import VMError

console = Console(highlight=False)


def show(text=""):
    console.print(text, markup=False)


def title(text):
    show(f"\n{text}")


def print_tokens(source):
    """Muestra los tokens del programa, agrupados por línea del código fuente."""
    grammar = (Path(__file__).parent / "grammar.lark").read_text(encoding="utf-8")
    lexer = Lark(grammar, parser="lalr", lexer="basic", start="start")
    by_line = {}
    for token in lexer.lex(source):
        by_line.setdefault(token.line, []).append(f"{token.type}({token.value})")
    for line, tokens in by_line.items():
        show(f"  línea {line}: " + " ".join(tokens))


def run(path):
    source = Path(path).read_text(encoding="utf-8")

    show("=" * 44)
    show("MathComp Compiler".center(44))
    show("=" * 44)
    show(f"Archivo: {path}")

    title("[1] SOURCE CODE")
    for number, line in enumerate(source.splitlines(), start=1):
        show(f"  {number:>3}  {line}")

    title("[2] TOKENS")
    try:
        print_tokens(source)
    except UnexpectedInput as error:
        show(f"  ERROR LÉXICO en línea {error.line}, columna {error.column}")
        return 1

    title("[3] ABSTRACT SYNTAX TREE")
    try:
        ast = parse(source)
    except SyntaxError as error:
        show(f"  ERROR SINTÁCTICO: {error}")
        return 1
    show(format_ast(ast))

    title("[4] SEMANTIC ANALYSIS")
    analyzer = SemanticAnalyzer()
    errors = analyzer.check_program(ast)
    table = Table(title="Tabla de símbolos")
    table.add_column("Variable")
    table.add_column("Tipo")
    for name, data_type in analyzer.symbol_table.symbols.items():
        table.add_row(name, data_type)
    console.print(table)
    if errors:
        for error in errors:
            show(f"  ERROR SEMÁNTICO: {error}")
        return 1
    show("  Semantic analysis successful.")

    try:
        print_backend_report(ast, console)
    except (CodegenError, DifferentiationError, VMError) as error:
        show(f"\n  ERROR: {error}")
        return 1
    return 0


def main():
    if len(sys.argv) != 2:
        show("Uso: python -m src.main <archivo.sym>")
        show("Ejemplo: python -m src.main tests/valid_math.sym")
        return 1
    return run(sys.argv[1])


if __name__ == "__main__":
    sys.exit(main())