# Máquina de pila de MathComp 

# Tabla de instrucciones

#   LOAD_CONST c    acc <- c
#   LOAD_EXPR "t"   acc <- expresión simbólica con texto t
#   LOAD x          acc <- variables[x]
#   STORE x         variables[x] <- acc
#   PUSH            stack.push(acc)
#   POP             stack.pop()              
#   ADD SUB MUL DIV POW      acc <- top_stack OP acc
#   EQ NE GT LT GE LE        acc <- top_stack OP acc  
#   NEG             acc <- -acc
#   TO_FLOAT        acc <- float(acc)         
#   MAKE_VECTOR n   acc <- n valores de la pila, el más profundo primero
#   PRINT           muestra acc

from dataclasses import dataclass, field
from typing import Any, Dict, List


class VMError(Exception):
    """Error en tiempo de ejecución de la máquina de pila."""


# VALORES E INSTRUCCIONES


@dataclass(frozen=True)
class SymExpr:
    """Valor de tipo Expr: una expresión simbólica guardada como texto."""
    text: str

    def __str__(self) -> str:
        return self.text


@dataclass(frozen=True)
class Instruction:
    op: str
    arg: Any = None

    def __str__(self) -> str:
        if self.arg is None:
            return self.op
        if self.op == "LOAD_EXPR":
            return f'{self.op} "{self.arg}"'
        return f"{self.op} {self.arg}"


def format_value(value: Any) -> str:
    """Texto con el que se imprime un valor."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "[" + ", ".join(format_value(v) for v in value) + "]"
    return str(value)


# ARITMÉTICA 

MAX_EXPONENT = 10_000      # evita cálculos gigantes 
MAX_INT_BITS = 14_000      


def _is_vector(value: Any) -> bool:
    return isinstance(value, list)


def _scalar_op(op: str, a: Any, b: Any) -> Any:
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op == "/":
        if b == 0:
            raise VMError("División por cero")
        return a / b
    if op == "^":
        if isinstance(a, int) and isinstance(b, int) and abs(a) > 1 and b > MAX_EXPONENT:
            raise VMError("Exponente demasiado grande")
        try:
            result = a ** b
        except ZeroDivisionError:
            raise VMError("0 elevado a un exponente negativo")
        except OverflowError:
            raise VMError("Desbordamiento numérico en la potencia")
        if isinstance(result, complex):
            raise VMError("La potencia no produce un número real")
        if isinstance(result, int) and result.bit_length() > MAX_INT_BITS:
            raise VMError("Resultado entero demasiado grande")
        return result
    if op == "==":
        return a == b
    if op == "!=":
        return a != b
    if op == ">":
        return a > b
    if op == "<":
        return a < b
    if op == ">=":
        return a >= b
    if op == "<=":
        return a <= b
    raise VMError(f"Operador desconocido: {op}")


def _vector_op(op: str, a: Any, b: Any) -> Any:
    """Operaciones con vectores (propuesta inicial; ajustar con semant.py)."""
    if op in ("==", "!=") and _is_vector(a) and _is_vector(b):
        return (a == b) if op == "==" else (a != b)

    if op in ("+", "-") and _is_vector(a) and _is_vector(b):
        if len(a) != len(b):
            raise VMError(f"Vectores de distinto tamaño ({len(a)} y {len(b)}) en '{op}'")
        return [_scalar_op(op, x, y) for x, y in zip(a, b)]

    if op == "*" and _is_vector(a) != _is_vector(b):      # escalar * vector
        vec, k = (a, b) if _is_vector(a) else (b, a)
        return [_scalar_op("*", x, k) for x in vec]

    if op == "/" and _is_vector(a) and not _is_vector(b):  # vector / escalar
        return [_scalar_op("/", x, b) for x in a]

    raise VMError(f"Operación '{op}' no definida entre {_type_name(a)} y {_type_name(b)}")


def _type_name(value: Any) -> str:
    if isinstance(value, SymExpr):
        return "Expr"
    if _is_vector(value):
        return "Vector"
    if isinstance(value, bool):
        return "Bool"
    if isinstance(value, int):
        return "Int"
    if isinstance(value, float):
        return "Float"
    return type(value).__name__


def apply_binary(op: str, a: Any, b: Any) -> Any:
    """Calcula  a OP b  (a = operando izquierdo, b = derecho)."""
    if isinstance(a, SymExpr) or isinstance(b, SymExpr):
        raise VMError("No se puede operar una expresión simbólica (Expr) en ejecución; usa eval()")
    if _is_vector(a) or _is_vector(b):
        return _vector_op(op, a, b)
    try:
        return _scalar_op(op, a, b)
    except TypeError:
        raise VMError(f"Operación '{op}' no definida entre {_type_name(a)} y {_type_name(b)}")


def apply_negate(value: Any) -> Any:
    if isinstance(value, SymExpr):
        raise VMError("No se puede negar una expresión simbólica (Expr) en ejecución")
    if _is_vector(value):
        return [-x for x in value]
    try:
        return -value
    except TypeError:
        raise VMError(f"No se puede negar un valor de tipo {_type_name(value)}")


BINARY_INSTRUCTIONS = {
    "ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/", "POW": "^",
    "EQ": "==", "NE": "!=", "GT": ">", "LT": "<", "GE": ">=", "LE": "<=",
}


# MÁQUINA VIRTUAL


@dataclass
class ExecutionResult:
    acc: Any
    outputs: List[Any]                       # valores impresos sin formatear
    variables: Dict[str, Any]
    executed: int                            # instrucciones ejecutadas
    max_stack: int                           # profundidad máxima de la pila
    trace: List[str] = field(default_factory=list)

    @property
    def printed(self) -> List[str]:
        return [format_value(v) for v in self.outputs]


class StackVM:
    def __init__(self, echo: bool = False, trace: bool = False, max_steps: int = 1_000_000):
        self.echo = echo              # True: PRINT escribe en consola
        self.trace = trace            # True: guarda el estado tras cada instrucción
        self.max_steps = max_steps
        self.acc: Any = None
        self.stack: List[Any] = []
        self.variables: Dict[str, Any] = {}
        self.outputs: List[Any] = []
        self.executed = 0
        self.max_stack = 0
        self.trace_lines: List[str] = []

    def run(self, instructions: List[Instruction]) -> ExecutionResult:
        for index, instr in enumerate(instructions):
            self.executed += 1
            if self.executed > self.max_steps:
                raise VMError("Se superó el máximo de instrucciones permitido")
            self._step(instr)
            self.max_stack = max(self.max_stack, len(self.stack))
            if self.trace:
                self.trace_lines.append(
                    f"{index:>3}  {str(instr):<24} acc={format_value(self.acc):<12} stack={self.stack}"
                )
        return ExecutionResult(self.acc, self.outputs, dict(self.variables),
                               self.executed, self.max_stack, self.trace_lines)

    # Una instrucción 
    def _step(self, instr: Instruction) -> None:
        op, arg = instr.op, instr.arg

        if op == "LOAD_CONST":
            self.acc = arg
        elif op == "LOAD_EXPR":
            self.acc = SymExpr(arg)
        elif op == "LOAD":
            if arg not in self.variables:
                raise VMError(f"Variable no definida en ejecución: {arg}")
            self.acc = self.variables[arg]
        elif op == "STORE":
            self.variables[arg] = self.acc
        elif op == "PUSH":
            self.stack.append(self.acc)
        elif op == "POP":
            if not self.stack:
                raise VMError("POP con la pila vacía")
            self.stack.pop()
        elif op in BINARY_INSTRUCTIONS:
            if not self.stack:
                raise VMError(f"{op} con la pila vacía")
            self.acc = apply_binary(BINARY_INSTRUCTIONS[op], self.stack[-1], self.acc)
        elif op == "NEG":
            self.acc = apply_negate(self.acc)
        elif op == "TO_FLOAT":
            if isinstance(self.acc, (int, float)) and not isinstance(self.acc, bool):
                self.acc = float(self.acc)
            else:
                raise VMError(f"No se puede convertir a Float un valor de tipo {_type_name(self.acc)}")
        elif op == "MAKE_VECTOR":
            if arg > len(self.stack):
                raise VMError("MAKE_VECTOR: faltan elementos en la pila")
            self.acc = self.stack[len(self.stack) - arg:]
            del self.stack[len(self.stack) - arg:]
        elif op == "PRINT":
            self.outputs.append(self.acc)
            if self.echo:
                print(format_value(self.acc))
        else:
            raise VMError(f"Instrucción desconocida: {op}")


def execute(instructions: List[Instruction], echo: bool = False, trace: bool = False) -> ExecutionResult:
    """Ejecuta una lista de instrucciones y devuelve el resultado completo."""
    return StackVM(echo=echo, trace=trace).run(instructions)