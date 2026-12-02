
# ast_printer.py

from .ast_nodes import (
    Program,
    Number,
    Variable,
    BinaryOp,
    UnaryOp,
    VectorLiteral,
    FunctionCall,
    LetDeclaration,
    PrintStatement,
    ExpressionStatement
)


def format_ast(node, prefix="", is_last=True, is_root=True):
    """
    Convierte el AST en una representación
    jerárquica y fácil de leer.
    """

    lines = []

    if is_root:
        connector = ""
        child_prefix = ""
    else:
        connector = "└── " if is_last else "├── "
        child_prefix = prefix + ("    " if is_last else "│   ")

    # Programa
    if isinstance(node, Program):
        label = "Program"

        children = node.statements

    # Declaración de variable
    elif isinstance(node, LetDeclaration):
        label = (
            f"LetDeclaration: {node.name} "
            f"(type={node.declared_type})"
        )

        children = [node.value]

    # Impresión
    elif isinstance(node, PrintStatement):
        label = "PrintStatement"

        children = [node.expression]

    # Expresión independiente
    elif isinstance(node, ExpressionStatement):
        label = "ExpressionStatement"

        children = [node.expression]

    # Operación binaria
    elif isinstance(node, BinaryOp):
        label = f"BinaryOp: {node.operator}"

        children = [node.left, node.right]

    # Operación unaria
    elif isinstance(node, UnaryOp):
        label = f"UnaryOp: {node.operator}"

        children = [node.operand]

    # Número
    elif isinstance(node, Number):
        label = f"Number: {node.value}"

        children = []

    # Variable
    elif isinstance(node, Variable):
        label = f"Variable: {node.name}"

        children = []

    # Vector
    elif isinstance(node, VectorLiteral):
        label = "VectorLiteral"

        children = node.elements

    # Llamada a función
    elif isinstance(node, FunctionCall):
        label = f"FunctionCall: {node.name}"

        children = node.arguments

    else:
        label = str(node)
        children = []

    lines.append(prefix + connector + label)

    # Recorrer recursivamente los hijos
    for index, child in enumerate(children):
        is_child_last = index == len(children) - 1

        lines.append(
            format_ast(
                child,
                prefix=child_prefix,
                is_last=is_child_last,
                is_root=False
            )
        )

    return "\n".join(lines)


def print_ast(ast, title="AST"):
    print(f"\n{title}")
    print("-" * 50)
    print(format_ast(ast))
    print("-" * 50)
