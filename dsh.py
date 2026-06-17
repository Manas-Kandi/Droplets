#!/usr/bin/env python3
"""
🫧  Droplet Shell (dsh) — The Droplet OS Terminal

A CLI shell where every input is a "droplet":
  Natural Language → Minimal Reasoning → Single Command → Result

Designed for 7B local models. The shell IS the operating system.

Usage:
  python dsh.py                    # Mock engine (no LLM needed)
  python dsh.py --ollama           # Use Ollama with local model
  python dsh.py --ollama --model llama3.2:3b  # Specify model
  python dsh.py --openai --model gpt-4o-mini  # Use OpenAI
"""

import sys
import os
import readline
import atexit
import argparse
from pathlib import Path

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from droplet_os import DropletOS
from droplet_engine import DropletEngine, Backend


# ── Terminal Colors ──

class Color:
    """ANSI color codes for terminal output."""
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    ITALIC = "\033[3m"

    # Foreground
    BLACK = "\033[30m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"

    # Bright
    BRIGHT_BLACK = "\033[90m"
    BRIGHT_RED = "\033[91m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_YELLOW = "\033[93m"
    BRIGHT_BLUE = "\033[94m"
    BRIGHT_MAGENTA = "\033[95m"
    BRIGHT_CYAN = "\033[96m"
    BRIGHT_WHITE = "\033[97m"

    # Background
    BG_BLUE = "\033[44m"
    BG_CYAN = "\033[46m"

    @staticmethod
    def droplet(text: str) -> str:
        return f"{Color.BRIGHT_CYAN}{text}{Color.RESET}"

    @staticmethod
    def thought(text: str) -> str:
        return f"{Color.DIM}{Color.ITALIC}{text}{Color.RESET}"

    @staticmethod
    def command(text: str) -> str:
        return f"{Color.BRIGHT_YELLOW}{text}{Color.RESET}"

    @staticmethod
    def result(text: str) -> str:
        return f"{Color.BRIGHT_WHITE}{text}{Color.RESET}"

    @staticmethod
    def error(text: str) -> str:
        return f"{Color.BRIGHT_RED}{text}{Color.RESET}"

    @staticmethod
    def success(text: str) -> str:
        return f"{Color.BRIGHT_GREEN}{text}{Color.RESET}"

    @staticmethod
    def info(text: str) -> str:
        return f"{Color.BRIGHT_BLUE}{text}{Color.RESET}"

    @staticmethod
    def muted(text: str) -> str:
        return f"{Color.DIM}{text}{Color.RESET}"

    @staticmethod
    def highlight(text: str) -> str:
        return f"{Color.BOLD}{Color.BRIGHT_CYAN}{text}{Color.RESET}"


# ── Shell State ──

class DropletShell:
    """The interactive droplet shell."""

    def __init__(self, engine: DropletEngine):
        self.os = DropletOS(engine=engine)
        self.running = True
        self.show_thoughts = True
        self._setup_readline()

    def _setup_readline(self):
        """Configure readline for history and completion."""
        histfile = os.path.join(os.path.expanduser("~"), ".droplet_history")

        try:
            readline.read_history_file(histfile)
            readline.set_history_length(1000)
        except (FileNotFoundError, PermissionError):
            pass

        try:
            atexit.register(readline.write_history_file, histfile)
        except Exception:
            pass

        # Tab completion for Droplet OS commands
        commands = [
            "ls", "cd", "mkdir", "touch", "rm", "cat", "echo",
            "grep", "find", "wc", "clear",
            "sys.info", "sys.help",
            "fs.read", "fs.write", "fs.tree",
            "proc.list", "proc.spawn", "proc.kill",
            "droplet.run", "droplet.list", "droplet.kill",
            "help", "exit", "quit",
        ]

        def completer(text, state):
            options = [c for c in commands if c.startswith(text)]
            if state < len(options):
                return options[state]
            return None

        readline.set_completer(completer)
        readline.parse_and_bind("tab: complete")

    def run(self):
        """Main shell loop."""
        # Boot sequence
        self._print_boot()
        print()

        while self.running:
            try:
                # Prompt
                prompt = self._build_prompt()
                user_input = input(prompt).strip()

                if not user_input:
                    continue

                # Handle shell builtins
                if self._handle_builtin(user_input):
                    continue

                # Process as a droplet
                self._process_droplet(user_input)

            except KeyboardInterrupt:
                print("\n")
                continue
            except EOFError:
                self._shutdown()
                break

    def _build_prompt(self) -> str:
        """Build the shell prompt string."""
        cwd = self.os.fs.cwd
        # Shorten home directory
        if cwd.startswith("/home/droplet"):
            cwd = "~" + cwd[len("/home/droplet"):]

        droplet_num = self.os.session.droplet_count

        parts = []
        parts.append(f"{Color.BRIGHT_CYAN}🫧{Color.RESET} ")
        parts.append(f"{Color.BOLD}{Color.BRIGHT_BLUE}{cwd}{Color.RESET}")
        parts.append(f" {Color.DIM}[#{droplet_num}]{Color.RESET}")
        parts.append(f"{Color.BRIGHT_CYAN} ›{Color.RESET} ")

        return "".join(parts)

    def _handle_builtin(self, user_input: str) -> bool:
        """Handle shell builtin commands. Returns True if handled."""
        cmd = user_input.lower().strip()

        if cmd in ("exit", "quit", "q"):
            self._shutdown()
            return True

        if cmd == "help":
            print(self.os._cmd_sys_help([]))
            return True

        if cmd == "toggle-thoughts":
            self.show_thoughts = not self.show_thoughts
            state = "ON" if self.show_thoughts else "OFF"
            print(f"  Thought display: {Color.success(state)}")
            return True

        if cmd == "history":
            self._print_history()
            return True

        if cmd == "stats":
            self._print_stats()
            return True

        # Direct command execution (bypass LLM)
        if cmd.startswith("!"):
            direct_cmd = user_input[1:].strip()
            result = self.os.execute(direct_cmd)
            print(result)
            return True

        return False

    def _process_droplet(self, user_input: str):
        """Process user input as a droplet."""
        droplet = self.os.process_intent(user_input)

        # Show the droplet visualization
        if self.show_thoughts:
            print(f"  {Color.muted('💭')} {Color.thought(droplet.thought)}")
            print(f"  {Color.muted('⚡')} {Color.command(f'$ {droplet.command}')}")

        # Show result
        if droplet.result:
            for line in droplet.result.split("\n"):
                if line.startswith("Error"):
                    print(f"  {Color.error(line)}")
                else:
                    print(f"  {line}")

        # Show latency if significant
        if droplet.latency_ms > 10:
            print(f"  {Color.muted(f'({droplet.latency_ms:.0f}ms)')}")

        print()

    def _print_boot(self):
        """Print the boot sequence."""
        print(self.os.boot_message())

        # Show engine info
        stats = self.os.engine.stats()
        print(f"  {Color.info('Engine:')} {stats['backend']} ({stats['model']})")
        print(f"  {Color.info('Mode:')}  natural language → droplet → command")
        print(f"  {Color.muted('Type \"help\" for commands, \"exit\" to quit, \"toggle-thoughts\" to hide thoughts')}")
        print()

    def _print_history(self):
        """Print droplet history."""
        if not self.os.history:
            print("  No droplets yet.")
            return

        print(f"\n  {Color.highlight('Droplet History')} ({len(self.os.history)} total)\n")
        for i, d in enumerate(self.os.history[-20:], 1):
            status = "✓" if d.success else "✗"
            status_color = Color.success if d.success else Color.error
            print(f"  {Color.muted(f'#{i}')} {status_color(status)} {Color.command(d.command)}")
            print(f"     {Color.thought(d.thought)}")
        print()

    def _print_stats(self):
        """Print engine and session statistics."""
        stats = self.os.engine.stats()
        s = self.os.session

        print(f"\n  {Color.highlight('Session Statistics')}\n")
        print(f"  Uptime:      {s.uptime_str}")
        print(f"  Droplets:    {s.droplet_count}")
        print(f"  Commands:    {s.commands_executed}")
        print(f"  Errors:      {s.errors}")
        print(f"  Processes:   {len(self.os.processes)}")
        print(f"  FS Nodes:    {self._count_fs_nodes()}")
        print()
        print(f"  {Color.highlight('Engine Statistics')}\n")
        print(f"  Backend:     {stats['backend']}")
        print(f"  Model:       {stats['model']}")
        print(f"  Generated:   {stats['droplets_generated']}")
        print(f"  Avg Latency: {stats['avg_latency_ms']:.1f}ms")
        print(f"  Total Time:  {stats['total_latency_ms']:.0f}ms")
        print()

    def _count_fs_nodes(self) -> int:
        """Count total nodes in the virtual file system."""
        def count(node):
            total = 1
            if node.is_dir:
                for child in node.children.values():
                    total += count(child)
            return total
        return count(self.os.fs.root)

    def _shutdown(self):
        """Graceful shutdown."""
        print(f"\n  {Color.muted('Shutting down Droplet OS...')}")
        stats = self.os.engine.stats()
        s = self.os.session
        gen = stats["droplets_generated"]
        lat = stats["avg_latency_ms"]
        print(f"  {Color.muted(f'Session: {s.droplet_count} droplets, {s.commands_executed} commands, {s.uptime_str}')}")
        print(f"  {Color.muted(f'Engine: {gen} generations, {lat:.1f}ms avg')}")
        print(f"  {Color.droplet('Goodbye! 🫧')}")
        self.running = False


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="🫧 Droplet Shell — The minimal reasoning terminal OS",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python dsh.py                          # Mock engine (no LLM needed)
  python dsh.py --ollama                 # Use Ollama with default model
  python dsh.py --ollama --model llama3.2:3b
  python dsh.py --openai --model gpt-4o-mini
        """,
    )

    parser.add_argument(
        "--ollama", action="store_true",
        help="Use Ollama backend for local LLM inference"
    )
    parser.add_argument(
        "--openai", action="store_true",
        help="Use OpenAI API backend"
    )
    parser.add_argument(
        "--model", type=str, default="llama3.2:3b",
        help="Model name (default: llama3.2:3b for ollama, gpt-4o-mini for openai)"
    )
    parser.add_argument(
        "--temperature", type=float, default=0.1,
        help="Model temperature (default: 0.1)"
    )
    parser.add_argument(
        "--no-thoughts", action="store_true",
        help="Hide the thought process, only show commands and results"
    )

    return parser.parse_args()


def main():
    args = parse_args()

    # Determine backend
    if args.ollama:
        backend = Backend.OLLAMA
    elif args.openai:
        backend = Backend.OPENAI
        if args.model == "llama3.2:3b":
            args.model = "gpt-4o-mini"
    else:
        backend = Backend.MOCK
        print(f"{Color.info('ℹ')}  No backend specified. Using {Color.highlight('mock engine')} (no LLM required).")
        print(f"   Use --ollama for local models or --openai for API access.\n")

    # Create engine
    engine = DropletEngine(
        backend=backend,
        model=args.model,
        temperature=args.temperature,
    )

    # Create and run shell
    shell = DropletShell(engine)
    if args.no_thoughts:
        shell.show_thoughts = False

    shell.run()


if __name__ == "__main__":
    main()
