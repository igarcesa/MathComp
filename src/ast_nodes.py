
# ast_nodes.py

from dataclasses import dataclass
from typing import List, Optional


# ==========================================
# NODOS BASE
# ==========================================

class ASTNode:
    """Clase base para todos los nodos del AST."""
    pass


class Expression(ASTNode):
    """Clase base para las expresiones."""
    pass


class Statement(ASTNode):
    """Clase base para las instrucciones."""
    pass


# ==========================================
# EXPRESIONES
# ==========================================

@dataclass
class Number(Expression):
    value: int | float


@dataclass
class Variable(Expression):
    name: str


@dataclass
class BinaryOp(Expression):
    operator: str
    left: Expression
    right: Expression


@dataclass
class UnaryOp(Expression):
    operator: str
    operand: Expression


@dataclass
class VectorLiteral(Expression):
    elements: List[Expression]


@dataclass
class FunctionCall(Expression):
    name: str
    arguments: List[Expression]


# ==========================================
# INSTRUCCIONES
# ==========================================

@dataclass
class LetDeclaration(Statement):
    name: str
    declared_type: str
    value: Expression


@dataclass
class PrintStatement(Statement):
    expression: Expression


@dataclass
class ExpressionStatement(Statement):
    expression: Expression


# ==========================================
# PROGRAMA
# ==========================================

@dataclass
class Program(ASTNode):
    statements: List[Statement]
