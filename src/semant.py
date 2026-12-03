
# semant.py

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
# TABLA DE SIMBOLOS
# ==========================================

class SymbolTable:

    def __init__(self):
        self.symbols = {}

    def declare(self, name, data_type):
        """
        Registra una variable y su tipo.
        No permite declaraciones duplicadas.
        """

        if name in self.symbols:
            return False

        self.symbols[name] = data_type
        return True

    def lookup(self, name):
        """
        Busca una variable en la tabla.
        Devuelve su tipo o None si no existe.
        """

        return self.symbols.get(name)


# ==========================================
# ANALIZADOR SEMANTICO
# ==========================================

class SemanticAnalyzer:

    VALID_TYPES = {
        "Int",
        "Float",
        "Bool",
        "Vector",
        "Expr"
    }

    def __init__(self):
        self.symbol_table = SymbolTable()
        self.errors = []

    # --------------------------------------
    # MÉTODO PRINCIPAL
    # --------------------------------------

    def check_program(self, program):

        for statement in program.statements:
            self.check_statement(statement)

        return self.errors

    # --------------------------------------
    # ANALISIS DE INSTRUCCIONES
    # --------------------------------------

    def check_statement(self, statement):

        # Declaración de variable
        if isinstance(statement, LetDeclaration):

            name = statement.name
            declared_type = statement.declared_type

            # Verificar que el tipo exista
            if declared_type not in self.VALID_TYPES:
                self.errors.append(
                    f"Tipo no válido: {declared_type}"
                )
                return

            # Verificar que no esté declarada
            # previamente
            if self.symbol_table.lookup(name) is not None:
                self.errors.append(
                    f"La variable '{name}' ya fue declarada."
                )
                return

            # Analizar el valor asignado
            value_type = self.infer_type(statement.value)

            # Comprobar compatibilidad
            if value_type is not None:

                if not self.is_compatible(
                    declared_type,
                    value_type
                ):
                    self.errors.append(
                        f"Error de tipos en '{name}': "
                        f"se esperaba {declared_type}, "
                        f"pero se obtuvo {value_type}."
                    )
                    return

            # Registrar la variable
            self.symbol_table.declare(
                name,
                declared_type
            )

        # Instrucción print
        elif isinstance(statement, PrintStatement):

            self.infer_type(statement.expression)

        # Expresión independiente
        elif isinstance(statement, ExpressionStatement):

            self.infer_type(statement.expression)

    # --------------------------------------
    # INFERENCIA DE TIPOS
    # --------------------------------------

    def infer_type(self, expression):

        # Número entero o decimal
        if isinstance(expression, Number):

            if isinstance(expression.value, int):
                return "Int"

            return "Float"

        # Variable
        elif isinstance(expression, Variable):

            variable_type = self.symbol_table.lookup(
                expression.name
            )

            if variable_type is None:
                self.errors.append(
                    f"Variable no declarada: "
                    f"'{expression.name}'."
                )
                return None

            return variable_type

        # Operaciones binarias
        elif isinstance(expression, BinaryOp):

            left_type = self.infer_type(expression.left)
            right_type = self.infer_type(expression.right)

            if left_type is None or right_type is None:
                return None

            operator = expression.operator

            # Operaciones aritméticas
            if operator in {"+", "-", "*", "/", "^"}:
                # Operaciones con vectores
                if "Vector" in {left_type, right_type}:
                    scalars = {"Int", "Float"}
                    if operator in {"+", "-"} and left_type == right_type == "Vector":
                        return "Vector"
                    if operator == "*" and (
                        (left_type == "Vector" and right_type in scalars)
                        or (left_type in scalars and right_type == "Vector")
                    ):
                        return "Vector"
                    if operator == "/" and left_type == "Vector" and right_type in scalars:
                        return "Vector"
                    self.errors.append(
                        f"Operación '{operator}' no válida "
                        f"entre {left_type} y {right_type}."
                    )
                    return None

                numeric_types = {"Int", "Float", "Expr"}

                if (
                    left_type not in numeric_types
                    or right_type not in numeric_types
                ):
                    self.errors.append(
                        f"Operación '{operator}' no válida "
                        f"entre {left_type} y {right_type}."
                    )
                    return None

                if "Expr" in {left_type, right_type}:
                    return "Expr"

                if operator == "/" or "Float" in {
                    left_type,
                    right_type
                }:
                    return "Float"

                return "Int"

            # Operaciones de comparación
            if operator in {
                "==", "!=", ">", "<", ">=", "<="
            }:

                if operator in {">", "<", ">=", "<="}:
                    if left_type not in {"Int", "Float"} or \
                       right_type not in {"Int", "Float"}:
                        self.errors.append(
                            f"Comparación '{operator}' no válida "
                            f"entre {left_type} y {right_type}."
                        )
                        return None

                elif left_type != right_type and not (
                    left_type in {"Int", "Float"}
                    and right_type in {"Int", "Float"}
                ):
                    self.errors.append(
                        f"No se pueden comparar "
                        f"{left_type} y {right_type}."
                    )
                    return None

                return "Bool"

        # Operaciones unarias
        elif isinstance(expression, UnaryOp):

            operand_type = self.infer_type(
                expression.operand
            )

            if operand_type is None:
                return None

            if operand_type in {"Int", "Float", "Expr"}:
                return operand_type

            if operand_type == "Vector" and expression.operator == "-":
                return "Vector"

            self.errors.append(
                f"Operación unaria '{expression.operator}' "
                f"no válida para {operand_type}."
            )
            return None

        # Vectores
        elif isinstance(expression, VectorLiteral):

            for element in expression.elements:
                element_type = self.infer_type(element)

                if element_type not in {
                    "Int", "Float"
                } and element_type is not None:
                    self.errors.append(
                        "Los elementos de un vector "
                        "deben ser numéricos."
                    )
                    return None

            return "Vector"

        # Llamadas a funciones
        elif isinstance(expression, FunctionCall):

            return self.check_function_call(expression)

        return None

    # --------------------------------------
    # COMPROBACION DE FUNCIONES
    # --------------------------------------

    def check_function_call(self, function):

        name = function.name
        arguments = function.arguments

        # diff(expresion, variable)
        if name == "diff":

            if len(arguments) != 2:
                self.errors.append(
                    "diff() requiere exactamente 2 argumentos."
                )
                return None

            expression_type = self.infer_type(arguments[0])

            # El segundo argumento identifica
            # la variable respecto a la que derivamos.
            if not isinstance(arguments[1], Variable):
                self.errors.append(
                    "El segundo argumento de diff() "
                    "debe ser una variable."
                )
                return None

            if expression_type in {"Int", "Float", "Expr"}:
                return "Expr"

            if expression_type is not None:
                self.errors.append(
                    "diff() requiere una expresión numérica."
                )

            return None

        # simplify(expresion)
        elif name == "simplify":

            if len(arguments) != 1:
                self.errors.append(
                    "simplify() requiere exactamente 1 argumento."
                )
                return None

            expression_type = self.infer_type(arguments[0])

            if expression_type in {"Int", "Float", "Expr"}:
                return "Expr"

            if expression_type is not None:
                self.errors.append(
                    "simplify() requiere una expresión numérica."
                )

            return None

        # eval(expresion)
        elif name == "eval":

            if len(arguments) != 1:
                self.errors.append(
                    "eval() requiere exactamente 1 argumento."
                )
                return None

            expression_type = self.infer_type(arguments[0])

            if expression_type in {"Int", "Float", "Expr"}:
                return "Float"

            if expression_type is not None:
                self.errors.append(
                    "eval() requiere una expresión numérica."
                )

            return None

        # Función desconocida
        else:
            self.errors.append(
                f"Función no definida: '{name}'."
            )
            return None

    # --------------------------------------
    # COMPATIBILIDAD DE TIPOS
    # --------------------------------------

    def is_compatible(self, expected, actual):

        if expected == actual:
            return True

        # Un entero puede asignarse a un Float
        if expected == "Float" and actual == "Int":
            return True

        # Una expresión simbólica puede
        # almacenarse en una variable Expr
        if expected == "Expr" and actual in {
            "Int", "Float"
        }:
            return True

        return False


# ==========================================
# FUNCION PUBLICA
# ==========================================

def check_program(program):

    analyzer = SemanticAnalyzer()

    return analyzer.check_program(program)
