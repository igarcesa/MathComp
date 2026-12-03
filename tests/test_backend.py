# tests/test_backend.py
# Pruebas del backend, ejecutar desde la raíz: python -m unittest discover -s tests -t . -v


import random
import unittest
from copy import deepcopy
from pathlib import Path

from src.ast_nodes import (
    Number, Variable, BinaryOp, UnaryOp, VectorLiteral, FunctionCall,
    LetDeclaration, PrintStatement, ExpressionStatement, Program,
)
from src.codegen import CodegenError, generate_code
from src.metrics import compare_programs, reduction_percent
from src.optimizer import (
    DifferentiationError, differentiate, expression_to_string, optimize,
    simplify, substitute,
)
from src.stack_vm import Instruction, VMError, execute

try:
    from src.parser import parse
except ImportError:          
    parse = None

TESTS_DIR = Path(__file__).parent


# atajos para construir ASTs 
def N(value):
    return Number(value)


def V(name):
    return Variable(name)


def B(op, left, right):
    return BinaryOp(op, left, right)


def call(name, *args):
    return FunctionCall(name, list(args))


def let(name, type_name, value):
    return LetDeclaration(name, type_name, value)


def show(node):
    return PrintStatement(node)


def run(*statements):
    """Compila y ejecuta un programa sin optimizar."""
    return execute(generate_code(Program(list(statements))))


def text(node):
    return expression_to_string(node)



class TestSimplify(unittest.TestCase):

    def test_constant_folding(self):
        self.assertEqual(simplify(B("+", N(2), B("*", N(3), N(4)))), N(14))

    def test_identities(self):
        x = V("x")
        casos = [
            (B("*", x, N(1)), x),
            (B("*", N(1), x), x),
            (B("+", x, N(0)), x),
            (B("+", N(0), x), x),
            (B("-", x, N(0)), x),
            (B("/", x, N(1)), x),
            (B("^", x, N(1)), x),
            (B("^", x, N(0)), N(1)),
            (B("*", N(0), x), N(0)),
            (B("*", x, N(0)), N(0)),
            (B("-", N(0), x), UnaryOp("-", x)),
            (B("*", x, N(-1)), UnaryOp("-", x)),
            (B("+", x, x), B("*", N(2), x)),
            (UnaryOp("-", UnaryOp("-", x)), x),
            (UnaryOp("-", N(5)), N(-5)),
            (UnaryOp("+", x), x),
        ]
        for entrada, esperado in casos:
            with self.subTest(entrada=text(entrada)):
                self.assertEqual(simplify(entrada), esperado)

    def test_nested_simplification(self):
        # (x + 0) * (2 + 3) -> x * 5
        expr = B("*", B("+", V("x"), N(0)), B("+", N(2), N(3)))
        self.assertEqual(simplify(expr), B("*", V("x"), N(5)))

    def test_division_by_zero_is_not_folded(self):
        expr = B("/", N(1), N(0))
        self.assertEqual(simplify(expr), expr)           # el error ocurre al ejecutar

    def test_zero_times_vector_is_kept(self):
        vec = VectorLiteral([N(1), N(2)])
        self.assertEqual(simplify(B("*", N(0), vec)), B("*", N(0), vec))

    def test_zero_times_vector_variable_is_kept(self):
        program = Program([
            let("v", "Vector", VectorLiteral([N(1), N(2)])),
            show(B("*", V("v"), N(0))),
        ])
        optimized = optimize(program)
        self.assertEqual(optimized.statements[1], show(B("*", V("v"), N(0))))
        self.assertEqual(execute(generate_code(optimized)).outputs, [[0, 0]])

    def test_original_ast_is_not_modified(self):
        program = Program([let("x", "Int", N(5)), show(B("+", B("*", V("x"), N(1)), N(0)))])
        copia = deepcopy(program)
        optimized = optimize(program)
        self.assertEqual(program, copia)                 # intacto
        self.assertEqual(optimized.statements[1], show(V("x")))
        self.assertIsNot(optimized, program)

    def test_expr_declarations_are_not_touched(self):
        program = Program([let("f", "Expr", B("*", V("x"), N(1)))])
        self.assertEqual(optimize(program), program)



class TestDifferentiate(unittest.TestCase):

    def test_known_derivatives(self):
        x = V("x")
        casos = [
            (B("^", x, N(2)), "2 * x"),
            (B("^", x, N(3)), "3 * x ^ 2"),
            (N(5), "0"),
            (V("y"), "0"),
            (x, "1"),
            (B("*", N(3), x), "3"),
            (B("*", x, x), "2 * x"),
            (B("+", x, B("^", x, N(2))), "1 + 2 * x"),
            (B("^", B("+", x, N(1)), N(2)), "2 * (x + 1)"),
            (B("/", N(1), x), "-1 / x ^ 2"),
            (UnaryOp("-", x), "-1"),
        ]
        for expr, esperado in casos:
            with self.subTest(expr=text(expr)):
                self.assertEqual(text(differentiate(expr, "x")), esperado)

    def test_variable_exponent_is_rejected(self):
        with self.assertRaises(DifferentiationError):
            differentiate(B("^", V("x"), V("x")), "x")

    def test_derivative_matches_numeric_derivative(self):
        x = V("x")
        funciones = [
            B("+", B("^", x, N(2)), B("*", N(3), x)),
            B("/", B("^", x, N(2)), B("+", x, N(1))),
            B("^", B("+", B("*", N(2), x), N(1)), N(3)),
            B("-", B("*", x, B("^", x, N(3))), N(4)),
        ]

        def valor(expr, x0):
            return execute(generate_code(substitute(expr, {"x": N(x0)}))).acc

        h = 1e-5
        for f in funciones:
            df = differentiate(f, "x")
            for x0 in (0.5, 1.0, 2.0, 3.5):
                with self.subTest(f=text(f), x0=x0):
                    numerica = (valor(f, x0 + h) - valor(f, x0 - h)) / (2 * h)
                    self.assertAlmostEqual(valor(df, x0), numerica, places=3)



class TestCodegenAndVM(unittest.TestCase):

    def test_expression_code_shape(self):
        expr = B("+", N(2), B("*", N(3), N(4)))
        code = [str(i) for i in generate_code(expr)]
        self.assertEqual(code, ["LOAD_CONST 2", "PUSH", "LOAD_CONST 3", "PUSH",
                                "LOAD_CONST 4", "MUL", "POP", "ADD", "POP"])

    def test_original_vs_optimized_code(self):
        expr = B("+", N(2), B("*", N(3), N(4)))
        original = execute(generate_code(expr))
        optimizado = execute(generate_code(optimize(expr)))
        self.assertEqual(original.acc, 14)
        self.assertEqual(optimizado.acc, 14)
        self.assertEqual((original.executed, optimizado.executed), (9, 1))
        self.assertEqual(original.max_stack, 2)

    def test_operand_order(self):
        casos = [
            (B("-", N(10), N(3)), 7),
            (B("/", N(8), N(2)), 4.0),
            (B("^", N(2), N(3)), 8),
            (B("^", N(2), B("^", N(3), N(2))), 512),      # 2 ^ (3 ^ 2)
            (B("-", B("-", N(10), N(3)), N(2)), 5),        # (10 - 3) - 2
            (UnaryOp("-", N(4)), -4),
            (B(">", N(3), N(2)), True),
            (B("==", N(3), N(2)), False),
        ]
        for expr, esperado in casos:
            with self.subTest(expr=text(expr)):
                self.assertEqual(execute(generate_code(expr)).acc, esperado)

    def test_let_and_print(self):
        result = run(let("x", "Int", N(5)), show(B("+", V("x"), N(3))))
        self.assertEqual(result.outputs, [8])
        self.assertEqual(result.variables, {"x": 5})

    def test_float_declaration_converts_value(self):
        result = run(let("y", "Float", N(2)), show(V("y")))
        self.assertEqual(result.printed, ["2.0"])

    def test_expression_statement_leaves_value_in_acc(self):
        self.assertEqual(run(ExpressionStatement(B("*", N(6), N(7)))).acc, 42)

    def test_vectors(self):
        v = VectorLiteral([N(1), N(2), N(3)])
        w = VectorLiteral([N(4), N(5), N(6)])
        casos = [
            (v, [1, 2, 3]),
            (B("+", v, w), [5, 7, 9]),
            (B("-", w, v), [3, 3, 3]),
            (B("*", N(2), v), [2, 4, 6]),
            (B("*", v, N(2)), [2, 4, 6]),
            (B("/", w, N(2)), [2.0, 2.5, 3.0]),
            (UnaryOp("-", v), [-1, -2, -3]),
            (VectorLiteral([]), []),
        ]
        for expr, esperado in casos:
            with self.subTest(expr=text(expr)):
                self.assertEqual(execute(generate_code(expr)).acc, esperado)

    def test_vector_errors(self):
        v = VectorLiteral([N(1), N(2)])
        w = VectorLiteral([N(1), N(2), N(3)])
        for expr in (B("+", v, N(1)), B("+", v, w), B("*", v, v), B("^", v, N(2))):
            with self.subTest(expr=text(expr)):
                with self.assertRaises(VMError):
                    execute(generate_code(expr))

    def test_runtime_errors(self):
        with self.assertRaises(VMError):
            execute(generate_code(B("/", N(1), N(0))))
        with self.assertRaises(VMError):
            execute(generate_code(V("no_existe")))
        with self.assertRaises(VMError):
            execute([Instruction("POP")])
        with self.assertRaises(VMError):
            execute([Instruction("ADD")])
        with self.assertRaises(VMError):
            execute([Instruction("SALTAR")])
        with self.assertRaises(VMError):
            execute(generate_code(B("^", N(2), N(10 ** 9))))

    def test_trace_records_every_instruction(self):
        result = execute(generate_code(B("+", N(1), N(2))), trace=True)
        self.assertEqual(len(result.trace), result.executed)

    def test_unknown_function(self):
        with self.assertRaises(CodegenError):
            generate_code(call("seno", N(1)))



class TestSymbolicFunctions(unittest.TestCase):

    def printed(self, *statements):
        return run(*statements).printed

    def test_diff(self):
        self.assertEqual(self.printed(show(call("diff", B("^", V("x"), N(2)), V("x")))), ["2 * x"])
        self.assertEqual(self.printed(show(call("diff", B("^", V("x"), N(3)), V("x")))), ["3 * x ^ 2"])

    def test_simplify(self):
        suma = B("+", N(2), B("*", N(3), N(4)))
        self.assertEqual(self.printed(show(call("simplify", suma))), ["14"])
        self.assertEqual(self.printed(show(call("simplify", B("*", V("x"), N(1))))), ["x"])
        self.assertEqual(self.printed(show(call("simplify", B("+", V("x"), N(0))))), ["x"])

    def test_eval(self):
        self.assertEqual(self.printed(show(call("eval", B("^", V("x"), N(2)), V("x"), N(3)))), ["9"])

    def test_eval_with_runtime_variable(self):
        programa = [let("y", "Int", N(4)),
                    show(call("eval", B("+", B("^", V("x"), N(2)), V("y")), V("x"), N(3)))]
        self.assertEqual(self.printed(*programa), ["13"])

    def test_expr_variables(self):
        f = let("f", "Expr", B("^", V("x"), N(3)))
        self.assertEqual(self.printed(f, show(V("f"))), ["x ^ 3"])
        self.assertEqual(self.printed(f, show(call("diff", V("f"), V("x")))), ["3 * x ^ 2"])
        self.assertEqual(self.printed(f, show(call("eval", V("f"), V("x"), N(2)))), ["8"])
        # diff dentro de eval
        self.assertEqual(
            self.printed(f, show(call("eval", call("diff", V("f"), V("x")), V("x"), N(2)))), ["12"])

    def test_expr_arithmetic_is_symbolic(self):
        f = let("f", "Expr", B("^", V("x"), N(2)))
        self.assertEqual(self.printed(f, show(B("+", V("f"), N(1)))), ["x ^ 2 + 1"])

    def test_expr_from_symbolic_call(self):
        g = let("g", "Expr", call("diff", B("^", V("x"), N(3)), V("x")))
        self.assertEqual(self.printed(g, show(V("g"))), ["3 * x ^ 2"])

    def test_invalid_calls(self):
        with self.assertRaises(CodegenError):
            generate_code(call("diff", B("^", V("x"), N(2)), N(3)))   # 2.º argumento no es variable
        with self.assertRaises(CodegenError):
            generate_code(call("simplify"))
        with self.assertRaises(CodegenError):
            generate_code(call("eval", V("x"), V("x")))                # falta el valor
        with self.assertRaises(DifferentiationError):
            generate_code(call("diff", B("^", V("x"), V("x")), V("x")))


def random_expression(rng, depth):
    if depth == 0 or rng.random() < 0.25:
        if rng.random() < 0.6:
            return N(rng.choice([0, 1, 2, 3, -1, 5]))
        return V(rng.choice("xyz"))
    op = rng.choice(["+", "-", "*", "^", "neg"])
    if op == "neg":
        return UnaryOp("-", random_expression(rng, depth - 1))
    if op == "^":
        return B("^", random_expression(rng, depth - 1), N(rng.choice([0, 1, 2, 3])))
    return B(op, random_expression(rng, depth - 1), random_expression(rng, depth - 1))


class TestOptimizationPreservesResults(unittest.TestCase):

    PROGRAMAS = [
        [show(B("+", N(2), B("*", N(3), N(4))))],
        [let("x", "Int", N(7)), show(B("+", B("*", V("x"), N(1)), N(0))), show(B("*", N(0), V("x")))],
        [let("x", "Int", N(7)), show(B("*", B("+", V("x"), N(0)), B("+", N(2), N(3))))],
        [let("y", "Float", B("-", N(10), B("*", N(4), N(2)))), show(V("y"))],
        [let("v", "Vector", VectorLiteral([N(1), N(2)])), show(B("*", V("v"), N(0))),
         show(B("+", V("v"), V("v")))],
        [let("x", "Int", N(3)), show(call("eval", B("^", V("x"), N(2)), V("x"), N(4)))],
        [let("x", "Int", N(3)), show(UnaryOp("-", UnaryOp("-", V("x"))))],
    ]

    def test_same_output_and_fewer_instructions(self):
        for programa in self.PROGRAMAS:
            with self.subTest(programa=[type(s).__name__ for s in programa]):
                comparacion = compare_programs(Program(programa))
                self.assertTrue(comparacion.same_output)
                self.assertLessEqual(len(comparacion.optimized_code), len(comparacion.original_code))
                self.assertLessEqual(comparacion.optimized_result.executed,
                                     comparacion.original_result.executed)

    def test_random_programs(self):
        rng = random.Random(2024)
        for caso in range(300):
            valores = [rng.randint(-4, 6) for _ in range(3)]
            programa = Program([
                let("x", "Int", N(valores[0])),
                let("y", "Int", N(valores[1])),
                let("z", "Int", N(valores[2])),
                show(random_expression(rng, 4)),
            ])
            with self.subTest(caso=caso):
                comparacion = compare_programs(programa)
                self.assertTrue(comparacion.same_output, text(programa.statements[-1].expression))

    def test_reduction_percent(self):
        self.assertEqual(reduction_percent(10, 6), 40.0)
        self.assertEqual(reduction_percent(0, 0), 0.0)

    def test_metrics_for_the_classic_example(self):
        comparacion = compare_programs(Program([show(B("+", N(2), B("*", N(3), N(4))))]))
        filas = {nombre: (a, b) for nombre, a, b in comparacion.rows()}
        self.assertEqual(filas["Instrucciones generadas"], (10, 2))      # + PRINT
        self.assertEqual(filas["Instrucciones ejecutadas"], (10, 2))



@unittest.skipIf(parse is None, "parser.py todavía no implementa parse()")
class TestEndToEnd(unittest.TestCase):
    """Usa los archivos .sym; se activa cuando el Integrante 1 entregue el parser."""

    def compile_file(self, name):
        source = (TESTS_DIR / name).read_text(encoding="utf-8")
        return compare_programs(parse(source))

    def test_valid_math(self):
        comparacion = self.compile_file("valid_math.sym")
        self.assertTrue(comparacion.same_output)
        self.assertEqual(comparacion.original_result.printed, ["8", "14", "512", "15.0"])

    def test_optimizations(self):
        comparacion = self.compile_file("optimizations.sym")
        self.assertTrue(comparacion.same_output)
        self.assertLess(len(comparacion.optimized_code), len(comparacion.original_code))

    def test_derivatives(self):
        comparacion = self.compile_file("derivatives.sym")
        self.assertTrue(comparacion.same_output)
        self.assertEqual(comparacion.original_result.printed,
                         ["2 * x", "3 * x ^ 2", "3 * x ^ 2", "14", "x", "x", "25", "75"])

    def test_vectors(self):
        comparacion = self.compile_file("vectors.sym")
        self.assertTrue(comparacion.same_output)
        self.assertEqual(comparacion.original_result.printed[1], "[5, 7, 9]")


if __name__ == "__main__":
    unittest.main()