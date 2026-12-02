# Optimización y cálculo simbólico de MathComp

from copy import deepcopy
from typing import Dict, Iterable, List, Optional

from .ast_nodes import (
    ASTNode, Expression, Number, Variable, BinaryOp, UnaryOp, VectorLiteral,
    FunctionCall, LetDeclaration, PrintStatement, ExpressionStatement, Program,
)
from .stack_vm import apply_binary, VMError

SYMBOLIC_FUNCTIONS = ("diff", "simplify", "eval")

ARITHMETIC_OPS = ("+", "-", "*", "/", "^")


class DifferentiationError(Exception):
    """La expresión no se puede derivar con las reglas implementadas."""


# UTILIDADES

def _is_num(node: ASTNode, value=None) -> bool:
    """¿Es un literal numérico (y, si se indica, igual a value)?"""
    if not isinstance(node, Number) or isinstance(node.value, bool):
        return False
    return value is None or node.value == value


def depends_on(node: ASTNode, variable: str) -> bool:
    """¿La expresión contiene la variable?"""
    if isinstance(node, Variable):
        return node.name == variable
    if isinstance(node, BinaryOp):
        return depends_on(node.left, variable) or depends_on(node.right, variable)
    if isinstance(node, UnaryOp):
        return depends_on(node.operand, variable)
    if isinstance(node, VectorLiteral):
        return any(depends_on(e, variable) for e in node.elements)
    if isinstance(node, FunctionCall):
        return any(depends_on(a, variable) for a in node.arguments)
    return False


def _maybe_vector(node: ASTNode, vector_vars: frozenset) -> bool:
    """¿Podría esta expresión valer un Vector? (para no aplicar  v * 0 -> 0)."""
    if isinstance(node, VectorLiteral):
        return True
    if isinstance(node, Variable):
        return node.name in vector_vars
    if isinstance(node, BinaryOp):
        return _maybe_vector(node.left, vector_vars) or _maybe_vector(node.right, vector_vars)
    if isinstance(node, UnaryOp):
        return _maybe_vector(node.operand, vector_vars)
    return False



# SIMPLIFICACIÓN

# Reglas 
# se aplican de abajo hacia arriba, hasta que ya no hay cambios:
#   plegado de constantes:  2 + 3 * 4 -> 14      
#   x + 0 -> x      0 + x -> x      x - 0 -> x      0 - x -> -x      x + x -> 2 * x
#   x * 1 -> x      1 * x -> x      x * -1 -> -x    x * 0 -> 0      0 * x -> 0  salvo que x sea Vector
#   x / 1 -> x
#   x ^ 1 -> x      x ^ 0 -> 1      1 ^ x -> 1
#   -(-x) -> x      -(5) -> -5      +x -> x


def simplify(node: ASTNode, vector_vars: Iterable[str] = ()) -> ASTNode:
    """Devuelve una copia simplificada de la expresión."""
    vv = frozenset(vector_vars)
    current = node
    for _ in range(50):                      # tope de seguridad
        following = _simplify_once(current, vv)
        if following == current:
            return following
        current = following
    return current


def _simplify_once(node: ASTNode, vv: frozenset) -> ASTNode:
    if isinstance(node, (Number, Variable)):
        return deepcopy(node)
    if isinstance(node, UnaryOp):
        return _simplify_unary(node.operator, _simplify_once(node.operand, vv))
    if isinstance(node, BinaryOp):
        left = _simplify_once(node.left, vv)
        right = _simplify_once(node.right, vv)
        return _simplify_binary(node.operator, left, right, vv)
    if isinstance(node, VectorLiteral):
        return VectorLiteral([_simplify_once(e, vv) for e in node.elements])
    if isinstance(node, FunctionCall):
        if node.name in SYMBOLIC_FUNCTIONS:
            return deepcopy(node)
        return FunctionCall(node.name, [_simplify_once(a, vv) for a in node.arguments])
    raise TypeError(f"Nodo no simplificable: {type(node).__name__}")


def _simplify_unary(op: str, operand: ASTNode) -> ASTNode:
    if op == "+":
        return operand
    if op == "-":
        if _is_num(operand):
            return Number(-operand.value)
        if isinstance(operand, UnaryOp) and operand.operator == "-":
            return operand.operand
    return UnaryOp(op, operand)


def _simplify_binary(op: str, left: ASTNode, right: ASTNode, vv: frozenset) -> ASTNode:
    # Plegado de constantes, usa la misma aritmética que la máquina de pila
    if op in ARITHMETIC_OPS and _is_num(left) and _is_num(right):
        try:
            return Number(apply_binary(op, left.value, right.value))
        except VMError:
            pass                               

    if op == "+":
        if _is_num(left, 0):
            return right
        if _is_num(right, 0):
            return left
        if left == right:
            return BinaryOp("*", Number(2), left)

    elif op == "-":
        if _is_num(right, 0):
            return left
        if _is_num(left, 0):
            return _simplify_unary("-", right)

    elif op == "*":
        if _is_num(left, 0) or _is_num(right, 0):
            other = right if _is_num(left, 0) else left
            if not _maybe_vector(other, vv):
                return Number(0)
        if _is_num(left, 1):
            return right
        if _is_num(right, 1):
            return left
        if _is_num(right, -1):
            return _simplify_unary("-", left)
        if _is_num(left, -1):
            return _simplify_unary("-", right)

    elif op == "/":
        if _is_num(right, 1):
            return left

    elif op == "^":
        if _is_num(right, 1):
            return left
        if _is_num(right, 0):
            return Number(1)
        if _is_num(left, 1):
            return Number(1)

    return BinaryOp(op, left, right)



# DERIVACIÓN SIMBÓLICA


# Reglas:  (u + v)' = u' + v'          (u - v)' = u' - v'
#          (u * v)' = u'v + uv'        (u / v)' = (u'v - uv') / v^2
#          (u ^ n)' = n * u^(n-1) * u'   (n no depende de la variable)
#          (-u)'    = -(u')            constante' = 0        x' = 1

def differentiate(node: ASTNode, variable: str) -> ASTNode:
    """Deriva respecto a `variable` y devuelve la derivada ya simplificada."""
    return simplify(_diff(node, variable))


def _diff(node: ASTNode, v: str) -> ASTNode:
    if not depends_on(node, v):
        return Number(0)
    if isinstance(node, Variable):                      
        return Number(1)

    if isinstance(node, UnaryOp):
        d = _diff(node.operand, v)
        return UnaryOp("-", d) if node.operator == "-" else d

    if isinstance(node, BinaryOp):
        u, w = node.left, node.right
        op = node.operator
        if op == "+":
            return BinaryOp("+", _diff(u, v), _diff(w, v))
        if op == "-":
            return BinaryOp("-", _diff(u, v), _diff(w, v))
        if op == "*":
            return BinaryOp("+",
                            BinaryOp("*", _diff(u, v), deepcopy(w)),
                            BinaryOp("*", deepcopy(u), _diff(w, v)))
        if op == "/":
            numerator = BinaryOp("-",
                                 BinaryOp("*", _diff(u, v), deepcopy(w)),
                                 BinaryOp("*", deepcopy(u), _diff(w, v)))
            return BinaryOp("/", numerator, BinaryOp("^", deepcopy(w), Number(2)))
        if op == "^":
            if depends_on(w, v):
                raise DifferentiationError(
                    "No se puede derivar una potencia cuyo exponente depende de la variable "
                    f"({expression_to_string(node)}): requeriría logaritmos")
            power = BinaryOp("^", deepcopy(u), BinaryOp("-", deepcopy(w), Number(1)))
            return BinaryOp("*", BinaryOp("*", deepcopy(w), power), _diff(u, v))
        raise DifferentiationError(f"No se puede derivar el operador '{op}'")

    raise DifferentiationError(f"No se puede derivar un nodo {type(node).__name__}")



# SUSTITUCIÓN  (la usa eval)

def substitute(node: ASTNode, bindings: Dict[str, ASTNode]) -> ASTNode:
    """Reemplaza cada Variable que aparezca en `bindings` por una copia de su expresión."""
    if isinstance(node, Variable):
        return deepcopy(bindings[node.name]) if node.name in bindings else deepcopy(node)
    if isinstance(node, Number):
        return deepcopy(node)
    if isinstance(node, UnaryOp):
        return UnaryOp(node.operator, substitute(node.operand, bindings))
    if isinstance(node, BinaryOp):
        return BinaryOp(node.operator, substitute(node.left, bindings),
                        substitute(node.right, bindings))
    if isinstance(node, VectorLiteral):
        return VectorLiteral([substitute(e, bindings) for e in node.elements])
    if isinstance(node, FunctionCall):
        return FunctionCall(node.name, [substitute(a, bindings) for a in node.arguments])
    raise TypeError(f"Nodo no sustituible: {type(node).__name__}")



# OPTIMIZACIÓN DE UN PROGRAMA COMPLETO


def optimize(ast: ASTNode) -> ASTNode:
    """
    Recibe un Program (o una instrucción / expresión) y devuelve un AST nuevo optimizado.
    - Las expresiones numéricas se simplifican.
    - Las declaraciones de tipo Expr y las llamadas diff/simplify/eval no se tocan:
      son datos simbólicos que resuelve codegen.py.
    """
    if isinstance(ast, Program):
        vector_vars: set = set()
        return Program([_optimize_statement(s, vector_vars) for s in ast.statements])
    if isinstance(ast, (LetDeclaration, PrintStatement, ExpressionStatement)):
        return _optimize_statement(ast, set())
    return simplify(ast)


def _optimize_statement(stmt: ASTNode, vector_vars: set) -> ASTNode:
    if isinstance(stmt, LetDeclaration):
        if stmt.declared_type == "Expr":
            value = deepcopy(stmt.value)
        else:
            value = simplify(stmt.value, vector_vars)
        if stmt.declared_type == "Vector":
            vector_vars.add(stmt.name)
        else:
            vector_vars.discard(stmt.name)
        return LetDeclaration(stmt.name, stmt.declared_type, value)
    if isinstance(stmt, PrintStatement):
        return PrintStatement(simplify(stmt.expression, vector_vars))
    if isinstance(stmt, ExpressionStatement):
        return ExpressionStatement(simplify(stmt.expression, vector_vars))
    raise TypeError(f"Instrucción desconocida: {type(stmt).__name__}")


# IMPRESIÓN DE EXPRESIONES


_PRECEDENCE = {"==": 1, "!=": 1, ">": 1, "<": 1, ">=": 1, "<=": 1,
               "+": 2, "-": 2, "*": 3, "/": 3, "^": 5}


def _precedence(node: ASTNode) -> int:
    if isinstance(node, BinaryOp):
        return _PRECEDENCE[node.operator]
    if isinstance(node, UnaryOp):
        return 4
    if _is_num(node) and node.value < 0:
        return 4
    return 6


def expression_to_string(node: ASTNode) -> str:
    if isinstance(node, Number):
        return str(node.value)
    if isinstance(node, Variable):
        return node.name
    if isinstance(node, VectorLiteral):
        return "[" + ", ".join(expression_to_string(e) for e in node.elements) + "]"
    if isinstance(node, FunctionCall):
        return f"{node.name}(" + ", ".join(expression_to_string(a) for a in node.arguments) + ")"
    if isinstance(node, UnaryOp):
        inner = expression_to_string(node.operand)
        if _precedence(node.operand) < 6:
            inner = f"({inner})"
        return f"{node.operator}{inner}"
    if isinstance(node, BinaryOp):
        p = _precedence(node)
        pl, pr = _precedence(node.left), _precedence(node.right)
        if node.operator == "^":                         # asociativa por la derecha
            wrap_left, wrap_right = pl <= p, pr < p
        elif p == 1:                                      # comparaciones: sin encadenar
            wrap_left, wrap_right = pl <= p, pr <= p
        else:                                             # + - * / asociativas por la izquierda
            wrap_left, wrap_right = pl < p, pr <= p or pr == 4
        left = expression_to_string(node.left)
        right = expression_to_string(node.right)
        if wrap_left:
            left = f"({left})"
        if wrap_right:
            right = f"({right})"
        return f"{left} {node.operator} {right}"
    raise TypeError(f"Nodo no imprimible: {type(node).__name__}")


def statement_to_string(stmt: ASTNode) -> str:
    if isinstance(stmt, LetDeclaration):
        return f"let {stmt.name}: {stmt.declared_type} = {expression_to_string(stmt.value)};"
    if isinstance(stmt, PrintStatement):
        return f"print({expression_to_string(stmt.expression)});"
    if isinstance(stmt, ExpressionStatement):
        return f"{expression_to_string(stmt.expression)};"
    raise TypeError(f"Instrucción desconocida: {type(stmt).__name__}")


def program_to_lines(program: Program) -> List[str]:
    return [statement_to_string(s) for s in program.statements]