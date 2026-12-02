# codegen.py

from typing import Dict, List

from .ast_nodes import (
    ASTNode, Number, Variable, BinaryOp, UnaryOp, VectorLiteral, FunctionCall,
    LetDeclaration, PrintStatement, ExpressionStatement, Program,
)
from .optimizer import differentiate, simplify, substitute, expression_to_string
from .stack_vm import Instruction

BINARY_OPCODES = {
    "+": "ADD", "-": "SUB", "*": "MUL", "/": "DIV", "^": "POW",
    "==": "EQ", "!=": "NE", ">": "GT", "<": "LT", ">=": "GE", "<=": "LE",
}


class CodegenError(Exception):
    """Error al generar código (función desconocida, argumentos inválidos...)."""


class CodeGenerator:
    def __init__(self):
        self.code: List[Instruction] = []
        self.expr_env: Dict[str, ASTNode] = {}       # variables de tipo Expr -> su AST

    def emit(self, op: str, arg=None) -> None:
        self.code.append(Instruction(op, arg))

    def gen_node(self, node: ASTNode) -> None:
        if isinstance(node, Program):
            for stmt in node.statements:
                self.gen_statement(stmt)
        elif isinstance(node, (LetDeclaration, PrintStatement, ExpressionStatement)):
            self.gen_statement(node)
        else:
            self.gen_expr(node)

    def gen_statement(self, stmt: ASTNode) -> None:
        if isinstance(stmt, LetDeclaration):
            self.gen_let(stmt)
        elif isinstance(stmt, PrintStatement):
            self.gen_expr(stmt.expression)
            self.emit("PRINT")
        elif isinstance(stmt, ExpressionStatement):
            self.gen_expr(stmt.expression)
        else:
            raise CodegenError(f"Instrucción desconocida: {type(stmt).__name__}")

    def gen_let(self, stmt: LetDeclaration) -> None:
        if stmt.declared_type == "Expr":
            resolved = simplify(self.resolve(stmt.value))
            self.expr_env[stmt.name] = resolved
            self.emit_symbolic(resolved)
        else:
            self.expr_env.pop(stmt.name, None)
            self.gen_expr(stmt.value)
            if stmt.declared_type == "Float":
                self.emit("TO_FLOAT")
        self.emit("STORE", stmt.name)

    def gen_expr(self, node: ASTNode) -> None:
        # eval calcula un valor numérico: se sustituye y se compila el resultado
        if isinstance(node, FunctionCall) and node.name == "eval":
            self.gen_expr(self.resolve(node))
            return

        # diff, simplify y las variables Expr producen un valor simbólico
        if self.is_symbolic(node):
            self.emit_symbolic(simplify(self.resolve(node)))
            return

        if isinstance(node, Number):
            self.emit("LOAD_CONST", node.value)

        elif isinstance(node, Variable):
            self.emit("LOAD", node.name)

        elif isinstance(node, UnaryOp):
            self.gen_expr(node.operand)
            if node.operator == "-":
                self.emit("NEG")
            elif node.operator != "+":
                raise CodegenError(f"Operador unario desconocido: {node.operator}")

        elif isinstance(node, BinaryOp):
            if node.operator not in BINARY_OPCODES:
                raise CodegenError(f"Operador binario desconocido: {node.operator}")
            self.gen_expr(node.left)
            self.emit("PUSH")
            self.gen_expr(node.right)
            self.emit(BINARY_OPCODES[node.operator])
            self.emit("POP")

        elif isinstance(node, VectorLiteral):
            for element in node.elements:
                self.gen_expr(element)
                self.emit("PUSH")
            self.emit("MAKE_VECTOR", len(node.elements))

        elif isinstance(node, FunctionCall):
            raise CodegenError(f"Función desconocida: {node.name}")

        else:
            raise CodegenError(f"Nodo desconocido: {type(node).__name__}")

    def is_symbolic(self, node: ASTNode) -> bool:
        """¿La expresión produce un valor de tipo Expr?"""
        if isinstance(node, Variable):
            return node.name in self.expr_env
        if isinstance(node, FunctionCall):
            return node.name in ("diff", "simplify")
        if isinstance(node, BinaryOp):
            return self.is_symbolic(node.left) or self.is_symbolic(node.right)
        if isinstance(node, UnaryOp):
            return self.is_symbolic(node.operand)
        return False

    def emit_symbolic(self, ast: ASTNode) -> None:
        """Carga un resultado simbólico: un número si quedó constante, si no su texto."""
        if isinstance(ast, Number):
            self.emit("LOAD_CONST", ast.value)
        else:
            self.emit("LOAD_EXPR", expression_to_string(ast))

    def resolve(self, node: ASTNode) -> ASTNode:
        """Expande variables Expr y llamadas diff / simplify / eval hasta obtener una expresión normal."""
        if isinstance(node, Variable):
            if node.name in self.expr_env:
                return self.expr_env[node.name]
            return node
        if isinstance(node, UnaryOp):
            return UnaryOp(node.operator, self.resolve(node.operand))
        if isinstance(node, BinaryOp):
            return BinaryOp(node.operator, self.resolve(node.left), self.resolve(node.right))
        if isinstance(node, VectorLiteral):
            return VectorLiteral([self.resolve(e) for e in node.elements])
        if isinstance(node, FunctionCall):
            if node.name == "diff":
                return self._resolve_diff(node)
            if node.name == "simplify":
                return self._resolve_simplify(node)
            if node.name == "eval":
                return self._resolve_eval(node)
            return FunctionCall(node.name, [self.resolve(a) for a in node.arguments])
        return node

    def _resolve_diff(self, call: FunctionCall) -> ASTNode:
        if len(call.arguments) != 2 or not isinstance(call.arguments[1], Variable):
            raise CodegenError("diff espera dos argumentos: diff(expresión, variable)")
        expression = self.resolve(call.arguments[0])
        return differentiate(expression, call.arguments[1].name)

    def _resolve_simplify(self, call: FunctionCall) -> ASTNode:
        if len(call.arguments) != 1:
            raise CodegenError("simplify espera un argumento: simplify(expresión)")
        return simplify(self.resolve(call.arguments[0]))

    def _resolve_eval(self, call: FunctionCall) -> ASTNode:
        if not call.arguments:
            raise CodegenError("eval espera al menos una expresión")
        expression = self.resolve(call.arguments[0])
        bindings = self._eval_bindings(call.arguments[1:])
        return simplify(substitute(expression, bindings))

    def _eval_bindings(self, args: List[ASTNode]) -> Dict[str, ASTNode]:
        """Sintaxis actual: eval(expr, x, 3, y, 4), pares (variable, valor)."""
        if len(args) % 2 != 0:
            raise CodegenError("eval espera pares variable, valor: eval(expr, x, 3)")
        bindings: Dict[str, ASTNode] = {}
        for name_node, value_node in zip(args[0::2], args[1::2]):
            if not isinstance(name_node, Variable):
                raise CodegenError("En eval, cada valor debe asignarse a una variable")
            bindings[name_node.name] = self.resolve(value_node)
        return bindings


def generate_code(ast: ASTNode) -> List[Instruction]:
    """Recibe un AST (Program, instrucción o expresión) y devuelve la lista de instrucciones."""
    generator = CodeGenerator()
    generator.gen_node(ast)
    return generator.code