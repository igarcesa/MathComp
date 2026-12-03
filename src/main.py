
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


# --------------------------------------------------
# FUNCIONES AUXILIARES
# --------------------------------------------------

def show(text=""):
    """Muestra texto en consola sin interpretar caracteres especiales."""
    console.print(text, markup=False)


def title(text):
    """Muestra los títulos de cada etapa del compilador."""
    show(f"\n{text}")


# --------------------------------------------------
# ANALISIS LEXICO
# --------------------------------------------------

def print_tokens(source):
    """Muestra los tokens del programa agrupados por línea."""

    grammar = (
        Path(__file__).parent / "grammar.lark"
    ).read_text(encoding="utf-8")

    lexer = Lark(
        grammar,
        parser="lalr",
        lexer="basic",
        start="start"
    )

    by_line = {}

    for token in lexer.lex(source):
        by_line.setdefault(token.line, []).append(
            f"{token.type}({token.value})"
        )

    for line, tokens in by_line.items():
        show(f"  línea {line}: " + " ".join(tokens))


# --------------------------------------------------
# PROCESO GENERAL DE COMPILACION
# --------------------------------------------------

def compile_source(source, source_name="Entrada por consola"):
    """
    Recibe código fuente como texto y ejecuta
    todas las etapas del compilador.
    """

    show("=" * 44)
    show("MathComp Compiler".center(44))
    show("=" * 44)
    show(f"Fuente: {source_name}")

    # 1. Código fuente
    title("[1] SOURCE CODE")

    for number, line in enumerate(source.splitlines(), start=1):
        show(f"  {number:>3}  {line}")

    # 2. Análisis léxico
    title("[2] TOKENS")

    try:
        print_tokens(source)

    except UnexpectedInput as error:
        show(
            f"  ERROR LÉXICO en línea "
            f"{error.line}, columna {error.column}"
        )
        return 1

    # 3. Análisis sintáctico
    title("[3] ABSTRACT SYNTAX TREE")

    try:
        ast = parse(source)

    except SyntaxError as error:
        show(f"  ERROR SINTÁCTICO: {error}")
        return 1

    show(format_ast(ast))

    # 4. Análisis semántico
    title("[4] SEMANTIC ANALYSIS")

    analyzer = SemanticAnalyzer()
    errors = analyzer.check_program(ast)

    # Mostrar tabla de símbolos
    table = Table(title="Tabla de símbolos")

    table.add_column("Variable")
    table.add_column("Tipo")

    for name, data_type in analyzer.symbol_table.symbols.items():
        table.add_row(name, data_type)

    console.print(table)

    if errors:
        for error in errors:
            show(f"  ERROR SEMÁNTICO: {error}")

        show("\nCompilación detenida por errores semánticos.")
        return 1

    show("  Semantic analysis successful.")

    # 5. Generación de código, optimización y ejecución
    title("[5] CODE GENERATION AND EXECUTION")

    try:
        print_backend_report(ast, console)

    except (
        CodegenError,
        DifferentiationError,
        VMError
    ) as error:
        show(f"\n  ERROR: {error}")
        return 1

    show("\nCompilación finalizada correctamente.")

    return 0


# --------------------------------------------------
# COMPILACION DESDE ARCHIVO
# --------------------------------------------------

def run(path):
    """Lee un archivo .sym y compila su contenido."""

    try:
        source = Path(path).read_text(encoding="utf-8")

    except FileNotFoundError:
        show(f"ERROR: No se encontró el archivo: {path}")
        return 1

    except OSError as error:
        show(f"ERROR al leer el archivo: {error}")
        return 1

    return compile_source(source, source_name=str(path))


# --------------------------------------------------
# ENTRADA INTERACTIVA POR CONSOLA
# --------------------------------------------------

def interactive_mode():
    """
    Permite al usuario escribir un programa
    matemático directamente en la terminal.
    """

    title("MATHCOMP - INTERACTIVE MODE")

    show("Escribe tu programa matemático.")
    show("Escribe END en una línea para finalizar.")
    show("")

    lines = []

    try:
        while True:
            line = input(">>> ")

            if line.strip() == "END":
                break

            lines.append(line)

    except KeyboardInterrupt:
        show("\nEntrada cancelada.")
        return 1

    source = "\n".join(lines)

    if not source.strip():
        show("No se ingresó ningún código.")
        return 1

    return compile_source(source)


# --------------------------------------------------
# MENU PRINCIPAL
# --------------------------------------------------

def main():

    # Si se proporciona un archivo como argumento,
    # se compila directamente sin mostrar el menú.

    if len(sys.argv) == 2:
        return run(sys.argv[1])

    if len(sys.argv) > 2:
        show("Uso: python -m src.main [archivo.sym]")
        return 1

    # Si no se proporciona ningún argumento,
    # se muestra el menú interactivo.

    while True:

        show("\n" + "=" * 44)
        show("MathComp Compiler".center(44))
        show("=" * 44)

        show("\nSelecciona el modo de entrada:")
        show("1. Ingresar código por consola")
        show("2. Compilar archivo .sym")
        show("3. Salir")

        option = input("\nOpción: ").strip()

        if option == "1":

            interactive_mode()

        elif option == "2":

            path = input("\nRuta del archivo .sym: ").strip()

            # Permite introducir rutas entre comillas.
            path = path.strip('"').strip("'")

            run(path)

        elif option == "3":

            show("\nSaliendo de MathComp...")
            return 0

        else:

            show("\nOpción no válida. Intenta nuevamente.")


# --------------------------------------------------
# PUNTO DE ENTRADA
# --------------------------------------------------

if __name__ == "__main__":
    sys.exit(main())
