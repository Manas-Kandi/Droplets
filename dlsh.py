#!/usr/bin/env python3
"""
🫧  Droplet Lang Shell (dlsh) — Live-Coding REPL

Type natural language. Watch it become Python. In real time.

Every line is a droplet:
  "read a CSV file"         →  import csv; with open(...) as f: ...
  "filter rows where age > 30" →  filtered = [r for r in rows if r['age'] > 30]
  "write results to JSON"   →  json.dump(results, f)

Usage:
  python dlsh.py                        # Mock compiler (no LLM)
  python dlsh.py --ollama               # Local 7B model via Ollama
  python dlsh.py --openai               # OpenAI API
  python dlsh.py --file program.drpl    # Compile a .drpl file
"""

import sys
import os
import readline
import atexit
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from droplet_lang import DropletLangCompiler, compile_file
from droplet_engine import DropletEngine, Backend


class Color:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    ITALIC = "\033[3m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"
    BRIGHT_BLACK = "\033[90m"
    BRIGHT_RED = "\033[91m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_YELLOW = "\033[93m"
    BRIGHT_BLUE = "\033[94m"
    BRIGHT_MAGENTA = "\033[95m"
    BRIGHT_CYAN = "\033[96m"
    BRIGHT_WHITE = "\033[97m"

    @staticmethod
    def droplet(text): return f"{Color.BRIGHT_CYAN}{text}{Color.RESET}"
    @staticmethod
    def thought(text): return f"{Color.DIM}{Color.ITALIC}{text}{Color.RESET}"
    @staticmethod
    def python(text): return f"{Color.BRIGHT_GREEN}{text}{Color.RESET}"
    @staticmethod
    def natural(text): return f"{Color.BRIGHT_BLUE}{text}{Color.RESET}"
    @staticmethod
    def error(text): return f"{Color.BRIGHT_RED}{text}{Color.RESET}"
    @staticmethod
    def muted(text): return f"{Color.DIM}{text}{Color.RESET}"
    @staticmethod
    def highlight(text): return f"{Color.BOLD}{Color.BRIGHT_CYAN}{text}{Color.RESET}"
    @staticmethod
    def line_num(text): return f"{Color.BRIGHT_BLACK}{text}{Color.RESET}"


class DropletLangREPL:
    """Interactive live-coding REPL for Droplet Lang."""

    def __init__(self, engine: DropletEngine):
        self.compiler = DropletLangCompiler(engine)
        self.running = True
        self.show_thoughts = True
        self.show_natural = True
        self.python_buffer: list[str] = []
        self.auto_indent = 0
        self._setup_readline()

    def _setup_readline(self):
        histfile = os.path.join(os.path.expanduser("~"), ".droplet_lang_history")
        try:
            readline.read_history_file(histfile)
            readline.set_history_length(1000)
        except (FileNotFoundError, PermissionError):
            pass
        try:
            atexit.register(readline.write_history_file, histfile)
        except Exception:
            pass

    def run(self):
        self._print_header()
        print()

        while self.running:
            try:
                prompt = self._build_prompt()
                raw_input = input(prompt)
                user_input = raw_input.strip()

                if not user_input:
                    self.auto_indent = max(0, self.auto_indent - 1)
                    continue

                if self._handle_builtin(user_input):
                    continue

                self._process_line(raw_input)

            except KeyboardInterrupt:
                print("\n")
                continue
            except EOFError:
                self._shutdown()
                break

    def _build_prompt(self) -> str:
        line_num = len(self.python_buffer) + 1
        return f"{Color.BRIGHT_CYAN}🫧{Color.RESET} {Color.line_num(f'{line_num:02d}')} {Color.BRIGHT_BLUE}›{Color.RESET} "

    def _handle_builtin(self, user_input: str) -> bool:
        cmd = user_input.lower().strip()

        if cmd in ("exit", "quit", "q"):
            self._shutdown()
            return True

        if cmd == "help":
            self._print_help()
            return True

        if cmd == "run":
            self._run_buffer()
            return True

        if cmd == "show":
            self._print_buffer()
            return True

        if cmd == "clear":
            self.python_buffer = []
            self.auto_indent = 0
            self.compiler.reset()
            print(f"  {Color.muted('Buffer cleared.')}")
            return True

        if cmd == "save":
            self._save_buffer()
            return True

        if cmd == "toggle-thoughts":
            self.show_thoughts = not self.show_thoughts
            state = "ON" if self.show_thoughts else "OFF"
            print(f"  Thought display: {Color.python(state)}")
            return True

        if cmd == "toggle-natural":
            self.show_natural = not self.show_natural
            state = "ON" if self.show_natural else "OFF"
            print(f"  Natural language display: {Color.natural(state)}")
            return True

        if cmd == "python":
            self._print_python_only()
            return True

        return False

    def _process_line(self, raw_input: str):
        # Apply auto-indent for block bodies
        if self.auto_indent > 0 and not raw_input.startswith((" ", "\t")):
            raw_input = "    " * self.auto_indent + raw_input.lstrip()

        compiled = self.compiler.compile_line(raw_input)
        indent = "    " * compiled.indent
        self.python_buffer.append(f"{indent}{compiled.python}")

        # Track indentation for next line
        py = compiled.python.strip()
        if py.endswith(":") and not py.startswith("else"):
            self.auto_indent = compiled.indent + 1
        elif py in ("else:", "elif"):
            self.auto_indent = compiled.indent
        elif compiled.indent == 0:
            self.auto_indent = 0

        # Show the transformation
        if self.show_natural:
            print(f"  {Color.muted('🗣️ ')}{Color.natural(compiled.source)}")
        if self.show_thoughts:
            print(f"  {Color.muted('💭 ')}{Color.thought(compiled.thought)}")
        print(f"  {Color.muted('→  ')}{Color.python(f'{indent}{compiled.python}')}")
        print()

    def _print_buffer(self):
        if not self.python_buffer:
            print(f"  {Color.muted('Buffer is empty.')}")
            return

        print(f"\n  {Color.highlight('Current Python Buffer')}\n")
        for i, line in enumerate(self.python_buffer, 1):
            print(f"  {Color.line_num(f'{i:02d}')} {Color.python(line)}")
        print()

    def _print_python_only(self):
        if not self.python_buffer:
            print(f"  {Color.muted('Buffer is empty.')}")
            return
        print()
        for line in self.python_buffer:
            print(line)
        print()

    def _run_buffer(self):
        if not self.python_buffer:
            print(f"  {Color.muted('Nothing to run.')}")
            return

        code = "\n".join(self.python_buffer)
        print(f"\n  {Color.highlight('Running...')}\n")
        print(f"  {Color.muted('─' * 40)}")

        try:
            exec(code, {"__builtins__": __builtins__})
        except Exception as e:
            print(f"  {Color.error(f'Error: {e}')}")

        print(f"  {Color.muted('─' * 40)}")
        print()

    def _save_buffer(self):
        if not self.python_buffer:
            print(f"  {Color.muted('Nothing to save.')}")
            return

        filename = "output.py"
        code = "\n".join(self.python_buffer)
        with open(filename, "w") as f:
            f.write(code)
        print(f"  Saved {len(self.python_buffer)} lines to {Color.python(filename)}")

    def _print_header(self):
        print(f"""
{Color.BRIGHT_CYAN}╔══════════════════════════════════════════════════════╗
║                                                      ║
║   🫧  DROPLET LANG  🫧                              ║
║   the language where syntax IS natural language       ║
║                                                      ║
║   Type what you want to do. Watch it become code.    ║
║                                                      ║
║   Commands:                                          ║
║     run              Execute the accumulated code     ║
║     show             Display the Python buffer        ║
║     python           Output pure Python (no colors)   ║
║     clear            Reset the buffer                 ║
║     save             Save buffer to output.py         ║
║     toggle-thoughts  Show/hide reasoning              ║
║     toggle-natural   Show/hide natural language       ║
║     help             Show examples                    ║
║     exit             Quit                             ║
║                                                      ║
╚══════════════════════════════════════════════════════╝{Color.RESET}
""")

    def _print_help(self):
        print(f"""
  {Color.highlight('Droplet Lang — Example Session')}

  Try typing these lines one at a time:

  {Color.natural('create a variable called name with value "World"')}
  {Color.muted('→')} {Color.python('name = "World"')}

  {Color.natural('define a function called greet that takes a name parameter')}
  {Color.muted('→')} {Color.python('def greet(name):')}

  {Color.natural('    return a greeting string with the name')}
  {Color.muted('→')} {Color.python('    return f"Hello, {name}!"')}

  {Color.natural('print the result of calling greet with name')}
  {Color.muted('→')} {Color.python('print(greet(name))')}

  Then type {Color.highlight('run')} to execute!

  {Color.muted('─' * 50)}

  {Color.highlight('Control Flow')}

  {Color.natural('if the score is greater than 90')}
  {Color.muted('→')} {Color.python('if score > 90:')}

  {Color.natural('for each item in the list')}
  {Color.muted('→')} {Color.python('for item in the_list:')}

  {Color.natural('while the count is less than 10')}
  {Color.muted('→')} {Color.python('while count < 10:')}

  {Color.muted('─' * 50)}

  {Color.highlight('Data Structures')}

  {Color.natural('create a list called numbers with values 1, 2, 3')}
  {Color.muted('→')} {Color.python('numbers = [1, 2, 3]')}

  {Color.natural('append 4 to numbers')}
  {Color.muted('→')} {Color.python('numbers.append(4)')}

  {Color.natural('get the length of numbers')}
  {Color.muted('→')} {Color.python('len(numbers)')}
""")

    def _shutdown(self):
        if self.python_buffer:
            print(f"\n  {Color.muted(f'Buffer has {len(self.python_buffer)} lines. Type \"save\" to keep them.')}")
        print(f"  {Color.droplet('Goodbye! 🫧')}")
        self.running = False


def parse_args():
    parser = argparse.ArgumentParser(
        description="🫧 Droplet Lang — Natural language programming REPL",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python dlsh.py                          # Mock compiler (no LLM)
  python dlsh.py --ollama                 # Local 7B model
  python dlsh.py --file program.drpl      # Compile a file
        """,
    )
    parser.add_argument("--ollama", action="store_true")
    parser.add_argument("--openai", action="store_true")
    parser.add_argument("--model", type=str, default="llama3.2:3b")
    parser.add_argument("--file", type=str, help="Compile a .drpl file instead of REPL")
    parser.add_argument("--no-thoughts", action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()

    if args.ollama:
        backend = Backend.OLLAMA
    elif args.openai:
        backend = Backend.OPENAI
        if args.model == "llama3.2:3b":
            args.model = "gpt-4o-mini"
    else:
        backend = Backend.MOCK

    engine = DropletEngine(backend=backend, model=args.model)

    if args.file:
        # File compilation mode
        python_code = compile_file(args.file, engine)
        print(python_code)
    else:
        # Interactive REPL mode
        repl = DropletLangREPL(engine)
        if args.no_thoughts:
            repl.show_thoughts = False
        repl.run()


if __name__ == "__main__":
    main()
