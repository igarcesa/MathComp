
# test_frontend.py

from src.parser import parse
from src.semant import check_program
from src.ast_printer import print_ast


# Leer el archivo de prueba
with open("tests/valid_math.sym", "r", encoding="utf-8") as file:
    source_code = file.read()


# 1. Analisis sintactico
print("=== ANALISIS SINTACTICO ===")

try:
    ast = parse(source_code)
    print("Programa sintacticamente correcto.")
    print_ast(ast, "AST ORIGINAL")

except SyntaxError as error:
    print(error)
    exit()


# 2. Analisis semantico
print("\n=== ANALISIS SEMANTICO ===")

errors = check_program(ast)

if errors:
    print("Se encontraron errores:")

    for error in errors:
        print("-", error)

else:
    print("Programa semantica y sintacticamente correcto.")
