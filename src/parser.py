
# parser.py

from lark import Lark, Transformer, UnexpectedInput
from pathlib import Path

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


# ==========================================
# TRANSFORMER: CONVIERTE EL PARSEO EN AST
# ==========================================

class ASTBuilder(Transformer):
    # Tipos de datos
    def type(self, items):
        return items[0]

    # Programa completo
    def start(self, items):
        return Program(list(items))

    # Tipos de datos
    def int_type(self, items):
        return "Int"

    def float_type(self, items):
        return "Float"

    def bool_type(self, items):
        return "Bool"

    def vector_type(self, items):
        return "Vector"

    def expr_type(self, items):
        return "Expr"

    # Declaración de variables
    def let_decl(self, items):
        name, declared_type, value = items

        return LetDeclaration(
            name=str(name),
            declared_type=declared_type,
            value=value
        )

    # Instrucción print
    def print_stmt(self, items):
        return PrintStatement(items[0])

    # Expresión como instrucción
    def expr_stmt(self, items):
        return ExpressionStatement(items[0])

    # Números
    def number(self, items):
        value = str(items[0])

        if "." in value:
            return Number(float(value))

        return Number(int(value))

    # Variables
    def variable(self, items):
        return Variable(str(items[0]))

    # Operaciones binarias
    def add(self, items):
        return BinaryOp("+", items[0], items[1])

    def subtract(self, items):
        return BinaryOp("-", items[0], items[1])

    def multiply(self, items):
        return BinaryOp("*", items[0], items[1])

    def divide(self, items):
        return BinaryOp("/", items[0], items[1])

    def power(self, items):
        return BinaryOp("^", items[0], items[1])

    # Comparaciones
    def equal(self, items):
        return BinaryOp("==", items[0], items[1])

    def not_equal(self, items):
        return BinaryOp("!=", items[0], items[1])

    def greater(self, items):
        return BinaryOp(">", items[0], items[1])

    def less(self, items):
        return BinaryOp("<", items[0], items[1])

    def greater_equal(self, items):
        return BinaryOp(">=", items[0], items[1])

    def less_equal(self, items):
        return BinaryOp("<=", items[0], items[1])

    # Operaciones unarias
    def negate(self, items):
        return UnaryOp("-", items[0])

    def positive(self, items):
        return UnaryOp("+", items[0])

    # Vectores
    def vector(self, items):
        return VectorLiteral(list(items))

    # Argumentos de funciones
    def arguments(self, items):
        return list(items)

    # Llamadas a funciones
    def function_call(self, items):
        name = str(items[0])

        if len(items) > 1:
            arguments = items[1]
        else:
            arguments = []

        return FunctionCall(
            name=name,
            arguments=arguments
        )


# ==========================================
# PARSER
# ==========================================

def parse(source_code: str) -> Program:
    """
    Recibe el código fuente de MathComp
    y devuelve un árbol de sintaxis abstracta.
    """

    try:
        # Cargar la gramática
        grammar_path = Path(__file__).parent / "grammar.lark"

        with open(grammar_path, "r", encoding="utf-8") as file:
            grammar = file.read()

        # Crear el parser de Lark
        parser = Lark(
            grammar,
            parser="lalr",
            start="start"
        )

        # Construir el árbol sintáctico
        syntax_tree = parser.parse(source_code)

        # Transformarlo a nuestro AST
        ast = ASTBuilder().transform(syntax_tree)

        return ast

    except UnexpectedInput as error:
        raise SyntaxError(
            f"Error de sintaxis en línea {error.line}, "
            f"columna {error.column}"
        ) from error
