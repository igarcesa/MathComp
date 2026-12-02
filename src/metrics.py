# metrics.py

from dataclasses import dataclass
from typing import List, Optional, Tuple

from rich.console import Console
from rich.table import Table
from rich.text import Text

from .ast_nodes import Program
from .codegen import generate_code
from .optimizer import optimize, program_to_lines
from .stack_vm import ExecutionResult, Instruction, execute


@dataclass
class Comparison:
    original_ast: Program
    optimized_ast: Program
    original_code: List[Instruction]
    optimized_code: List[Instruction]
    original_result: ExecutionResult
    optimized_result: ExecutionResult

    @property
    def same_output(self) -> bool:
        """Mismos valores impresos (se comparan los valores, no el texto: 0 == 0.0)."""
        return self.original_result.outputs == self.optimized_result.outputs

    def rows(self) -> List[Tuple[str, int, int]]:
        o, p = self.original_result, self.optimized_result
        return [
            ("Instrucciones generadas", len(self.original_code), len(self.optimized_code)),
            ("Instrucciones ejecutadas", o.executed, p.executed),
            ("Profundidad máxima de pila", o.max_stack, p.max_stack),
        ]


def reduction_percent(original: int, optimized: int) -> float:
    """Reducción = (original - optimizado) / original * 100."""
    if original == 0:
        return 0.0
    return (original - optimized) / original * 100


def compare_programs(program: Program) -> Comparison:
    """Compila y ejecuta el programa sin optimizar y optimizado, con la misma entrada."""
    optimized_ast = optimize(program)
    original_code = generate_code(program)
    optimized_code = generate_code(optimized_ast)
    return Comparison(
        program, optimized_ast,
        original_code, optimized_code,
        execute(original_code), execute(optimized_code),
    )


def _print_code(console: Console, code: List[Instruction]) -> None:
    for index, instr in enumerate(code):
        console.print(f"  {index:>3}  {instr}", markup=False)


def print_backend_report(program: Program, console: Optional[Console] = None) -> Comparison:
    """Imprime las secciones [5] a [9] de la salida del compilador y devuelve la comparación."""
    console = console or Console(highlight=False)
    comparison = compare_programs(program)

    console.print("\n[5] ORIGINAL CODE", markup=False)
    _print_code(console, comparison.original_code)

    console.print("\n[6] OPTIMIZATION", markup=False)
    original_lines = program_to_lines(comparison.original_ast)
    optimized_lines = program_to_lines(comparison.optimized_ast)
    changes = [(a, b) for a, b in zip(original_lines, optimized_lines) if a != b]
    if changes:
        table = Table(show_lines=False)
        table.add_column("Original")
        table.add_column("Optimized")
        for before, after in changes:
            table.add_row(Text(before), Text(after))
        console.print(table)
    else:
        console.print("  No se aplicaron optimizaciones.", markup=False)

    console.print("\n[7] OPTIMIZED CODE", markup=False)
    _print_code(console, comparison.optimized_code)

    console.print("\n[8] EXECUTION RESULTS", markup=False)
    console.print(f"  Original : {comparison.original_result.printed}", markup=False)
    console.print(f"  Optimized: {comparison.optimized_result.printed}", markup=False)
    status = "OK - los resultados coinciden" if comparison.same_output else "ERROR - los resultados NO coinciden"
    console.print(f"  {status}", markup=False)

    console.print("\n[9] PERFORMANCE COMPARISON", markup=False)
    table = Table()
    table.add_column("Metric")
    table.add_column("Original", justify="right")
    table.add_column("Optimized", justify="right")
    table.add_column("Reduction", justify="right")
    for name, original, optimized in comparison.rows():
        table.add_row(name, str(original), str(optimized),
                      f"{reduction_percent(original, optimized):.1f}%")
    console.print(table)
    return comparison