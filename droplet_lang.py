"""
Droplet Lang — A programming language where syntax IS natural language.

Philosophy: Every line you type is a droplet.
  Natural Language → (context-aware reasoning) → Python Code

The compiler accumulates context as it goes:
  - Variables in scope
  - Defined functions and their signatures
  - Active imports
  - Indentation level

.drpl files are Droplet Programming Language source files.
Each line compiles to one or more lines of Python.

Supports:
  - Mock compiler (pattern-matching, no LLM needed)
  - Ollama compiler (local 7B model)
  - OpenAI compiler (for comparison)
"""

import re
import ast
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Tuple
from enum import Enum

from droplet_engine import DropletEngine, DropletContext, Droplet, Backend


@dataclass
class CodeContext:
    """Accumulated context for code generation."""
    imports: List[str] = field(default_factory=list)
    variables: Dict[str, str] = field(default_factory=dict)  # name -> type hint
    functions: Dict[str, str] = field(default_factory=dict)  # name -> signature
    classes: List[str] = field(default_factory=list)
    previous_lines: List[str] = field(default_factory=list)
    indent_level: int = 0
    in_function: bool = False
    in_loop: bool = False
    in_conditional: bool = False
    in_class: bool = False
    current_function: str = ""
    returns_value: bool = False

    def snapshot(self) -> str:
        """A compact summary for the LLM context window."""
        parts = []
        if self.imports:
            parts.append(f"imports: {', '.join(self.imports)}")
        if self.variables:
            vars_str = ", ".join(f"{k}:{v}" for k, v in self.variables.items())
            parts.append(f"vars: {vars_str}")
        if self.functions:
            funcs_str = ", ".join(self.functions.values())
            parts.append(f"funcs: {funcs_str}")
        if self.indent_level > 0:
            parts.append(f"indent: {self.indent_level}")
        if self.previous_lines:
            recent = self.previous_lines[-3:]
            parts.append(f"recent: {'; '.join(recent)}")
        return " | ".join(parts) if parts else "(top level)"


@dataclass
class CompiledLine:
    """One compiled line of Droplet Lang."""
    source: str          # The natural language input
    python: str          # The generated Python code
    thought: str         # One-sentence reasoning
    indent: int = 0      # Indentation level


class DropletLangCompiler:
    """
    Compiles .drpl (Droplet Programming Language) to Python.

    Each line of natural language is a droplet that generates code.
    Context accumulates: variables, functions, imports, indentation.
    """

    def __init__(self, engine: Optional[DropletEngine] = None):
        self.engine = engine or DropletEngine(backend=Backend.MOCK)
        self.context = CodeContext()
        self.compiled: List[CompiledLine] = []

    def compile_line(self, natural_language: str) -> CompiledLine:
        """Compile a single line of natural language to Python code."""
        # Determine indentation from the source
        indent = 0
        stripped = natural_language.strip()
        if natural_language != stripped:
            indent = (len(natural_language) - len(natural_language.lstrip())) // 4
        self.context.indent_level = indent

        # Build the droplet context
        ctx = DropletContext(
            cwd="",
            last_command=self.compiled[-1].python if self.compiled else "",
            last_result="",
            system_state=self.context.snapshot(),
            user_intent=stripped,
        )

        # Generate code
        if self.engine.backend == Backend.MOCK:
            python_code, thought = self._mock_compile(stripped)
        else:
            droplet = self.engine.reason(ctx)
            python_code = droplet.command
            thought = droplet.thought

        # Update context
        self._update_context(stripped, python_code)
        self.context.previous_lines.append(python_code)

        compiled = CompiledLine(
            source=stripped,
            python=python_code,
            thought=thought,
            indent=indent,
        )
        self.compiled.append(compiled)
        return compiled

    def compile_file(self, source: str) -> str:
        """Compile a full .drpl source to Python."""
        self.context = CodeContext()
        self.compiled = []

        lines = source.strip().split("\n")
        python_lines = []

        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                python_lines.append(line)
                continue

            compiled = self.compile_line(line)
            indent_str = "    " * compiled.indent
            python_lines.append(f"{indent_str}{compiled.python}")

        return "\n".join(python_lines)

    def _update_context(self, source: str, code: str):
        """Update accumulated context from generated code."""
        # Track imports
        import_match = re.match(r'(?:from\s+\S+\s+)?import\s+(.+)', code)
        if import_match:
            self.context.imports.append(import_match.group(1))

        # Track variable assignments
        assign_match = re.match(r'(\w+)\s*=\s*(.+)', code)
        if assign_match and not code.strip().startswith(("if", "for", "while", "def", "class")):
            var_name = assign_match.group(1)
            # Guess type from the value
            value = assign_match.group(2).strip()
            type_hint = "any"
            if value.startswith('"') or value.startswith("'"):
                type_hint = "str"
            elif value.isdigit():
                type_hint = "int"
            elif value.startswith("["):
                type_hint = "list"
            elif value.startswith("{"):
                type_hint = "dict"
            elif value in ("True", "False"):
                type_hint = "bool"
            elif "()" in value:
                type_hint = "callable"
            self.context.variables[var_name] = type_hint

        # Track function definitions
        func_match = re.match(r'def\s+(\w+)\((.*?)\):', code)
        if func_match:
            name = func_match.group(1)
            params = func_match.group(2)
            self.context.functions[name] = f"{name}({params})"
            self.context.in_function = True
            self.context.current_function = name

        # Track return statements
        if code.strip().startswith("return "):
            self.context.returns_value = True

        # Track control flow changes
        if code.strip().startswith(("if ", "elif ", "else:")):
            self.context.in_conditional = True
        if code.strip().startswith(("for ", "while ")):
            self.context.in_loop = True
            # Track loop variable
            loop_match = re.match(r'for\s+(\w+)\s+in\s+', code.strip())
            if loop_match:
                self.context.variables[loop_match.group(1)] = "any"
        if code.strip().startswith("class "):
            class_match = re.match(r'class\s+(\w+)', code)
            if class_match:
                self.context.classes.append(class_match.group(1))
            self.context.in_class = True

    def _mock_compile(self, intent: str) -> Tuple[str, str]:
        """
        Pattern-matching code generator. No LLM required.
        Maps natural language programming concepts to Python code.
        """
        intent_lower = intent.lower().strip()

        # ── Imports ──
        m = re.match(r'import\s+(.+)', intent_lower)
        if m:
            lib = m.group(1).strip()
            return f"import {lib}", f"Importing {lib}"

        m = re.match(r'from\s+(\S+)\s+import\s+(.+)', intent_lower)
        if m:
            return f"from {m.group(1)} import {m.group(2)}", f"Importing {m.group(2)} from {m.group(1)}"

        # ── Function definitions ──
        m = re.match(r'(?:define\s+)?(?:a\s+)?(?:new\s+)?function\s+(?:called\s+|named\s+)?(\w+)\s*(?:that\s+)?(?:takes?\s+)?(.*)', intent_lower)
        if m:
            name = m.group(1)
            params_raw = m.group(2).strip().rstrip(":")
            # Parse parameters
            params = []
            if params_raw and params_raw not in ("no parameters", "nothing", "no args", ""):
                # Split on commas or "and"
                param_parts = re.split(r',|\band\b', params_raw)
                for p in param_parts:
                    p = p.strip().strip("()")
                    # Extract parameter name
                    param_match = re.match(r'(?:a\s+|an\s+|the\s+)?(?:parameter\s+|param\s+|arg\s+|argument\s+)?(\w+)', p)
                    if param_match:
                        params.append(param_match.group(1))
            self.context.in_function = True
            self.context.current_function = name
            self.context.functions[name] = f"{name}({', '.join(params)})"
            return f"def {name}({', '.join(params)}):", f"Defining function {name}"

        # ── Class definitions ──
        m = re.match(r'(?:define\s+)?(?:a\s+)?(?:new\s+)?class\s+(?:called\s+|named\s+)?(\w+)', intent_lower)
        if m:
            name = m.group(1)
            # Check for inheritance
            inherits = ""
            inh_match = re.search(r'(?:extends|inherits from|subclass of)\s+(\w+)', intent_lower)
            if inh_match:
                inherits = f"({inh_match.group(1)})"
            self.context.in_class = True
            self.context.classes.append(name)
            return f"class {name}{inherits}:", f"Defining class {name}"

        # ── HTTP requests (before variable assignment to avoid false match on "make") ──
        m = re.match(r'(?:make|send|do)\s+(?:a\s+)?(?:GET|get)\s+request\s+to\s+(.+)', intent_lower)
        if m:
            url = self._expression_to_python(m.group(1).strip().rstrip("."))
            if "requests" not in str(self.context.imports):
                self.context.imports.append("requests")
            return f"requests.get({url})", f"Making GET request to {url}"

        m = re.match(r'(?:make|send|do)\s+(?:a\s+)?(?:POST|post)\s+request\s+to\s+(.+?)(?:\s+with\s+(.+))?$', intent_lower)
        if m:
            url = self._expression_to_python(m.group(1).strip().rstrip("."))
            data = m.group(2)
            if data:
                data_py = self._expression_to_python(data.strip().rstrip("."))
                return f"requests.post({url}, json={data_py})", f"Making POST request to {url}"
            return f"requests.post({url})", f"Making POST request to {url}"

        # ── Function calls (before variable assignment) ──
        m = re.match(r'call\s+(\w+)\s*(?:with\s+)?(.+)', intent_lower)
        if m:
            func = m.group(1)
            args = m.group(2).strip().rstrip(".")
            python_args = self._args_to_python(args)
            return f"{func}({python_args})", f"Calling {func}"

        # ── Raise exception (before variable assignment) ──
        m = re.match(r'(?:raise|throw)\s+(?:an?\s+)?(?:exception|error)\s*(?:with\s+|saying\s+)?(.+)', intent_lower)
        if m:
            msg = self._expression_to_python(m.group(1).strip().rstrip("."))
            return f"raise Exception({msg})", f"Raising exception"

        # ── List/dict creation (must come before general assignment) ──
        m = re.match(r'(?:create|set|make|define)\s+(?:a\s+)?(?:new\s+)?(list|array)\s+(?:called\s+|named\s+)?(\w+)\s*(?:with\s+)?(?:values?\s+)?(.+)', intent_lower)
        if m:
            name = m.group(2)
            values_raw = m.group(3).strip().rstrip(".")
            vals = [self._value_to_python(v.strip()) for v in re.split(r',|\band\b', values_raw) if v.strip()]
            self.context.variables[name] = "list"
            return f"{name} = [{', '.join(vals)}]", f"Creating list {name}"

        m = re.match(r'(?:create|set|make|define)\s+(?:a\s+)?(?:new\s+)?(dict|dictionary|object|map)\s+(?:called\s+|named\s+)?(\w+)', intent_lower)
        if m:
            name = m.group(2)
            self.context.variables[name] = "dict"
            return f"{name} = {{}}", f"Creating dict {name}"

        # ── Variable assignment ──
        m = re.match(r'(?:create|set|make|define|let)\s+(?:a\s+)?(?:new\s+)?(?:variable\s+)?(?:called\s+|named\s+)?(\w+)\s+(?:to|as|equal to|equals|=|be|with|as\s+)?\s*(?:value\s+)?(.+)', intent_lower)
        if m:
            name = m.group(1)
            value = m.group(2).strip().rstrip(".")
            python_val = self._value_to_python(value)
            self.context.variables[name] = "any"
            return f"{name} = {python_val}", f"Assigning {python_val} to {name}"

        # ── Return statement ──
        m = re.match(r'return\s+(.+)', intent_lower)
        if m:
            val = m.group(1).strip().rstrip(".")
            python_val = self._expression_to_python(val)
            return f"return {python_val}", f"Returning {python_val}"

        # ── If statements ──
        m = re.match(r'if\s+(.+)', intent_lower)
        if m:
            condition = self._condition_to_python(m.group(1))
            return f"if {condition}:", f"Checking if {condition}"

        m = re.match(r'else\s*if\s+(.+)', intent_lower)
        if m:
            condition = self._condition_to_python(m.group(1))
            return f"elif {condition}:", f"Else-if {condition}"

        m = re.match(r'(?:else|otherwise)\s*:?\s*$', intent_lower)
        if m:
            return "else:", "Else branch"

        # ── Loops ──
        m = re.match(r'for\s+(?:each\s+)?(?:item\s+|element\s+|value\s+)?(\w+)\s+in\s+(.+)', intent_lower)
        if m:
            var = m.group(1)
            iterable = m.group(2).strip().rstrip(":")
            python_iter = self._value_to_python(iterable)
            return f"for {var} in {python_iter}:", f"Looping over {python_iter}"

        m = re.match(r'while\s+(.+)', intent_lower)
        if m:
            condition = self._condition_to_python(m.group(1))
            return f"while {condition}:", f"While {condition}"

        # ── Try/Except ──
        m = re.match(r'try\s*:?\s*$', intent_lower)
        if m:
            return "try:", "Starting try block"

        m = re.match(r'except\s*(.+)?', intent_lower)
        if m:
            exc = m.group(1).strip() if m.group(1) else "Exception as e"
            return f"except {exc}:", f"Catching {exc}"

        # ── Print ──
        m = re.match(r'print\s+(.+)', intent_lower)
        if m:
            val = self._expression_to_python(m.group(1).strip().rstrip("."))
            return f"print({val})", f"Printing {val}"

        m = re.match(r'(?:show|display|output|log)\s+(.+)', intent_lower)
        if m:
            val = self._expression_to_python(m.group(1).strip().rstrip("."))
            return f"print({val})", f"Printing {val}"

        # ── List/dict operations ──
        m = re.match(r'(?:append|add)\s+(.+?)\s+to\s+(\w+)', intent_lower)
        if m:
            val = self._value_to_python(m.group(1).strip())
            lst = m.group(2)
            return f"{lst}.append({val})", f"Appending to {lst}"

        # ── Comments ──
        m = re.match(r'(?:comment|note)\s*:?\s*(.+)', intent_lower)
        if m:
            return f"# {m.group(1)}", f"Adding comment"

        # ── Pass ──
        if intent_lower in ("pass", "do nothing", "skip", "noop"):
            return "pass", "No operation"

        # ── Break / Continue ──
        if intent_lower in ("break", "stop loop", "exit loop"):
            return "break", "Breaking out of loop"
        if intent_lower in ("continue", "next iteration", "skip to next"):
            return "continue", "Continuing to next iteration"

        # ── Default: try to interpret as a simple expression or function call ──
        # If it looks like a function call: "get the length of X"
        m = re.match(r'(?:get|find|calculate|compute)\s+(?:the\s+)?(.+?)\s+of\s+(.+)', intent_lower)
        if m:
            op = m.group(1).strip()
            target = self._value_to_python(m.group(2).strip())
            op_map = {
                "length": "len",
                "type": "type",
                "sum": "sum",
                "max": "max",
                "min": "min",
                "sorted": "sorted",
            }
            py_func = op_map.get(op, op)
            return f"{py_func}({target})", f"Getting {op} of {target}"

        # Fallback: treat as a raw expression
        return intent, f"Using as expression: {intent[:40]}"

    def _value_to_python(self, value: str) -> str:
        """Convert a natural language value to Python syntax."""
        value = value.strip()

        # Already looks like Python
        if value.startswith(("'", '"', "[", "{", "(")):
            return value
        if value in ("True", "False", "None"):
            return value
        if value.replace(".", "").replace("-", "").isdigit():
            return value

        # String literals: "hello world" → "hello world"
        # If it's a quoted string in natural language, keep it
        if value.startswith('"') and value.endswith('"'):
            return value
        if value.startswith("'") and value.endswith("'"):
            return value

        # Common patterns
        if value in ("nothing", "null", "nil", "empty"):
            return "None"
        if value in ("true", "yes"):
            return "True"
        if value in ("false", "no"):
            return "False"

        # If it contains spaces and isn't a known variable, quote it
        if " " in value and value not in self.context.variables:
            return f'"{value}"'

        return value

    def _condition_to_python(self, condition: str) -> str:
        """Convert natural language condition to Python."""
        condition = condition.strip().rstrip(":")

        # Strip articles before variable names
        condition = re.sub(r'\b(the|a|an)\s+(?=\w)', '', condition)

        # Replace natural language operators
        condition = re.sub(r'\bis\s+equal\s+to\b', '==', condition)
        condition = re.sub(r'\bequals\b', '==', condition)
        condition = re.sub(r'\bis\s+not\s+equal\s+to\b', '!=', condition)
        condition = re.sub(r'\bnot\s+equals?\b', '!=', condition)
        condition = re.sub(r'\bis\s+greater\s+than\b', '>', condition)
        condition = re.sub(r'\bis\s+less\s+than\b', '<', condition)
        condition = re.sub(r'\bis\s+not\b', 'is not', condition)
        condition = re.sub(r'\bis\b(?!\s+not)', '==', condition)
        condition = re.sub(r'\band\b', 'and', condition)
        condition = re.sub(r'\bor\b', 'or', condition)

        return condition.strip()

    def _expression_to_python(self, expr: str) -> str:
        """Convert a natural language expression to Python.
        Tries to interpret as code before falling back to string literal."""
        expr = expr.strip()

        # Already looks like Python code
        if any(op in expr for op in ['(', '[', '{', '==', '!=', '>', '<', '+', '-', '*', '/']):
            return expr

        # Known variable references: "calling greet with name" -> "greet(name)"
        m = re.match(r'(?:the\s+)?(?:result\s+of\s+)?(?:calling\s+)?(\w+)\s+(?:with|using)\s+(.+)', expr)
        if m:
            func = m.group(1)
            args = self._args_to_python(m.group(2))
            return f"{func}({args})"

        # f-string pattern: "a greeting string with the name" -> f"a greeting string with {name}"
        # If it contains known variables, make it an f-string
        known_vars = [v for v in self.context.variables if v in expr]
        if known_vars:
            result = expr
            for v in known_vars:
                result = result.replace(v, f"{{{v}}}")
            return f'f"{result}"'

        # If it's a single word that's a known variable, return as-is
        if expr in self.context.variables:
            return expr

        # Fall back to string literal
        return self._value_to_python(expr)

    def _args_to_python(self, args: str) -> str:
        """Convert natural language arguments to Python."""
        if not args.strip():
            return ""
        # Split on commas or "and"
        parts = re.split(r',|\band\b', args)
        python_parts = [self._value_to_python(p.strip()) for p in parts if p.strip()]
        return ", ".join(python_parts)

    def reset(self):
        """Reset compiler state for a new compilation."""
        self.context = CodeContext()
        self.compiled = []


def compile_drpl(source: str, engine: Optional[DropletEngine] = None) -> str:
    """Convenience function: compile .drpl source to Python."""
    compiler = DropletLangCompiler(engine)
    return compiler.compile_file(source)


def compile_file(path: str, engine: Optional[DropletEngine] = None) -> str:
    """Compile a .drpl file to Python."""
    with open(path, "r") as f:
        source = f.read()
    return compile_drpl(source, engine)
