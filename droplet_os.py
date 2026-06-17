"""
Droplet OS Kernel — The heart of the operating system.

Manages:
  - Virtual processes (proc)
  - System information (sys)
  - Droplet script execution (droplet.run)
  - Command dispatch and execution
  - Session state

This is NOT a real OS kernel. It's a Python simulation that
feels like an OS. The "hardware" is the Python runtime.
The "processes" are async tasks. The "file system" is DropletFS.

The point: a 7B model can reason about this simplified OS model
because it's small, consistent, and predictable.
"""

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Callable, Any
from enum import Enum

from droplet_fs import DropletFS
from droplet_engine import DropletEngine, DropletContext, Droplet, Backend
from droplet_lang import DropletLangCompiler


class ProcState(Enum):
    RUNNING = "running"
    SLEEPING = "sleeping"
    STOPPED = "stopped"
    ZOMBIE = "zombie"


@dataclass
class VirtualProcess:
    """A virtual process in Droplet OS."""
    pid: str
    name: str
    command: str
    state: ProcState = ProcState.RUNNING
    spawned_at: float = field(default_factory=time.time)
    cpu_time: float = 0.0


@dataclass
class DropletSession:
    """Tracks a droplet shell session."""
    droplet_count: int = 0
    commands_executed: int = 0
    errors: int = 0
    start_time: float = field(default_factory=time.time)

    @property
    def uptime_seconds(self) -> float:
        return time.time() - self.start_time

    @property
    def uptime_str(self) -> str:
        s = int(self.uptime_seconds)
        h, s = divmod(s, 3600)
        m, s = divmod(s, 60)
        if h > 0:
            return f"{h}h {m}m {s}s"
        elif m > 0:
            return f"{m}m {s}s"
        return f"{s}s"


class DropletOS:
    """
    Droplet OS Kernel.

    This is the "operating system" — it owns the file system,
    manages processes, dispatches commands, and tracks session state.
    """

    def __init__(self, engine: Optional[DropletEngine] = None):
        self.fs = DropletFS()
        self.engine = engine or DropletEngine(backend=Backend.MOCK)
        self.session = DropletSession()
        self.processes: Dict[str, VirtualProcess] = {}
        self.history: List[Droplet] = []
        self._command_registry: Dict[str, Callable] = {}
        self._register_commands()

    def _register_commands(self):
        """Register all built-in Droplet OS commands."""
        self._command_registry = {
            # File system
            "ls": self._cmd_ls,
            "cd": self._cmd_cd,
            "mkdir": self._cmd_mkdir,
            "touch": self._cmd_touch,
            "rm": self._cmd_rm,
            "cat": self._cmd_cat,
            "echo": self._cmd_echo,
            "grep": self._cmd_grep,
            "find": self._cmd_find,
            "wc": self._cmd_wc,
            "clear": self._cmd_clear,

            # System
            "sys.info": self._cmd_sys_info,
            "sys.help": self._cmd_sys_help,

            # File system views
            "fs.read": self._cmd_cat,
            "fs.write": self._cmd_fs_write,
            "fs.tree": self._cmd_fs_tree,

            # Process management
            "proc.list": self._cmd_proc_list,
            "proc.spawn": self._cmd_proc_spawn,
            "proc.kill": self._cmd_proc_kill,

            # Droplet management
            "droplet.run": self._cmd_droplet_run,
            "droplet.list": self._cmd_droplet_list,
            "droplet.kill": self._cmd_droplet_kill,
            "lang.compile": self._cmd_lang_compile,
        }

    def execute(self, command: str) -> str:
        """Execute a command in Droplet OS. Returns the output."""
        self.session.commands_executed += 1

        if not command.strip():
            return ""

        parts = command.strip().split()
        cmd_name = parts[0]
        args = parts[1:] if len(parts) > 1 else []

        # Handle pipe to file (>)
        if ">" in parts:
            redirect_idx = parts.index(">")
            cmd_parts = parts[:redirect_idx]
            output_path = parts[redirect_idx + 1] if redirect_idx + 1 < len(parts) else None
            if cmd_parts and output_path:
                cmd_name = cmd_parts[0]
                args = cmd_parts[1:]
                result = self._dispatch(cmd_name, args)
                self.fs.write(output_path, result)
                return f"Redirected output to {output_path}"
            return "Invalid redirect syntax"

        return self._dispatch(cmd_name, args)

    def _dispatch(self, cmd_name: str, args: List[str]) -> str:
        """Dispatch a command to its handler."""
        if cmd_name in self._command_registry:
            try:
                return self._command_registry[cmd_name](args)
            except Exception as e:
                self.session.errors += 1
                return f"Error executing '{cmd_name}': {e}"

        # Try as a path (cd shorthand)
        node, _ = self.fs.resolve(cmd_name)
        if node and node.is_dir:
            success, msg = self.fs.cd(cmd_name)
            return msg

        return f"Command not found: {cmd_name}. Type sys.help for available commands."

    # ── File System Commands ──

    def _cmd_ls(self, args: List[str]) -> str:
        path = args[0] if args else ""
        nodes = self.fs.ls(path)
        if not nodes:
            return "(empty directory)"

        lines = []
        for node in nodes:
            if node.is_dir:
                lines.append(f"  📁 {node.name}/")
            else:
                size_str = f"{node.size}B" if node.size < 1024 else f"{node.size // 1024}KB"
                lines.append(f"  📄 {node.name}  ({size_str})")

        return "\n".join(lines) if lines else "(empty)"

    def _cmd_cd(self, args: List[str]) -> str:
        if not args:
            self.fs.cwd = "/home/droplet"
            return f"Changed to /home/droplet"
        success, msg = self.fs.cd(args[0])
        return msg

    def _cmd_mkdir(self, args: List[str]) -> str:
        if not args:
            return "Usage: mkdir <path>"
        success, msg = self.fs.mkdir(args[0])
        return msg

    def _cmd_touch(self, args: List[str]) -> str:
        if not args:
            return "Usage: touch <path>"
        success, msg = self.fs.touch(args[0])
        return msg

    def _cmd_rm(self, args: List[str]) -> str:
        if not args:
            return "Usage: rm <path>"
        recursive = "-r" in args or "-rf" in args
        target = args[-1] if args else ""
        success, msg = self.fs.rm(target, recursive)
        return msg

    def _cmd_cat(self, args: List[str]) -> str:
        if not args:
            return "Usage: cat <path>"
        content, msg = self.fs.read(args[0])
        if content is None:
            return msg
        return content

    def _cmd_echo(self, args: List[str]) -> str:
        return " ".join(args)

    def _cmd_grep(self, args: List[str]) -> str:
        if len(args) < 1:
            return "Usage: grep <pattern> [path]"
        pattern = args[0]
        path = args[1] if len(args) > 1 else ""
        return self.fs.grep(pattern, path)

    def _cmd_find(self, args: List[str]) -> str:
        if len(args) < 1:
            return "Usage: find <pattern> [path]"
        pattern = args[0]
        path = args[1] if len(args) > 1 else ""
        return self.fs.find(pattern, path)

    def _cmd_wc(self, args: List[str]) -> str:
        if not args:
            return "Usage: wc <path>"
        return self.fs.wc(args[0])

    def _cmd_clear(self, args: List[str]) -> str:
        return "\033[2J\033[H"

    def _cmd_fs_write(self, args: List[str]) -> str:
        if len(args) < 2:
            return "Usage: fs.write <path> <content>"
        path = args[0]
        content = " ".join(args[1:])
        success, msg = self.fs.write(path, content)
        return msg

    def _cmd_fs_tree(self, args: List[str]) -> str:
        path = args[0] if args else ""
        return self.fs.tree(path)

    # ── System Commands ──

    def _cmd_sys_info(self, args: List[str]) -> str:
        engine_stats = self.engine.stats()
        lines = [
            "╔══════════════════════════════════════╗",
            "║        🫧  DROPLET OS  🫧            ║",
            "╠══════════════════════════════════════╣",
            f"║  Version:    v0.1.0-alpha            ║",
            f"║  Uptime:     {self.session.uptime_str:<22}║",
            f"║  Droplets:   {self.session.droplet_count:<22}║",
            f"║  Commands:   {self.session.commands_executed:<22}║",
            f"║  Errors:     {self.session.errors:<22}║",
            f"║  Processes:  {len(self.processes):<22}║",
            f"║  CWD:        {self.fs.cwd:<22}║",
            "╠══════════════════════════════════════╣",
            f"║  Engine:     {engine_stats['backend']:<22}║",
            f"║  Model:      {engine_stats['model']:<22}║",
            f"║  Avg Latency:{engine_stats['avg_latency_ms']:.1f}ms{' ' * (15 - len(f'{engine_stats["avg_latency_ms"]:.1f}'))}║",
            "╚══════════════════════════════════════╝",
        ]
        return "\n".join(lines)

    def _cmd_sys_help(self, args: List[str]) -> str:
        return """
🫧  DROPLET OS — AVAILABLE COMMANDS

📁 FILE SYSTEM:
  ls [path]           List directory contents
  cd [path]           Change directory
  mkdir <path>        Create a directory
  touch <path>        Create an empty file
  rm [-r] <path>      Remove a file or directory
  cat <path>          Display file contents
  echo <text>         Print text
  grep <pattern> [p]  Search for pattern in files
  find <pattern> [p]  Find files by glob pattern
  wc <path>           Count lines/words/chars
  fs.tree [path]      Show file system tree
  fs.write <p> <txt>  Write content to a file

🖥️  SYSTEM:
  sys.info            Show system information
  sys.help            Show this help
  clear               Clear the screen

⚙️  PROCESSES:
  proc.list           List virtual processes
  proc.spawn <name>   Spawn a virtual process
  proc.kill <pid>     Terminate a process

🫧  DROPLETS:
  droplet.run <file>  Execute a .drp droplet script
  droplet.list        List active droplets
  droplet.kill <id>   Stop a running droplet

💡 TIP: Just type what you want to do in natural language.
        The droplet engine will convert it to a command.
"""

    # ── Process Commands ──

    def _cmd_proc_list(self, args: List[str]) -> str:
        if not self.processes:
            return "No virtual processes running."

        lines = ["PID       NAME         STATE       CPU_TIME"]
        lines.append("-" * 50)
        for proc in self.processes.values():
            lines.append(
                f"{proc.pid[:8]:<10}{proc.name:<13}{proc.state.value:<12}{proc.cpu_time:.2f}s"
            )
        return "\n".join(lines)

    def _cmd_proc_spawn(self, args: List[str]) -> str:
        if not args:
            return "Usage: proc.spawn <name> [command]"
        name = args[0]
        cmd = " ".join(args[1:]) if len(args) > 1 else "idle"
        pid = str(uuid.uuid4())[:8]
        proc = VirtualProcess(pid=pid, name=name, command=cmd)
        self.processes[pid] = proc
        return f"Spawned process [{pid}] {name} ({cmd})"

    def _cmd_proc_kill(self, args: List[str]) -> str:
        if not args:
            return "Usage: proc.kill <pid>"
        pid = args[0]
        if pid in self.processes:
            proc = self.processes[pid]
            proc.state = ProcState.STOPPED
            del self.processes[pid]
            return f"Killed process [{pid}] {proc.name}"
        return f"No process with PID {pid}"

    # ── Droplet Commands ──

    def _cmd_droplet_run(self, args: List[str]) -> str:
        """Execute a .drp droplet script or compile a .drpl file."""
        if not args:
            return "Usage: droplet.run <path/to/script.drp>"

        path = args[0]
        content, msg = self.fs.read(path)
        if content is None:
            return msg

        if path.endswith(".drpl"):
            compiler = DropletLangCompiler(self.engine)
            python_code = compiler.compile_file(content)
            return f"Compiled {path} to Python:\n{python_code}"

        results = []
        for line in content.strip().split("\n"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            result = self.execute(line)
            results.append(f"  $ {line}")
            for r_line in result.split("\n"):
                results.append(f"    {r_line}")

        return "\n".join(results)

    def _cmd_lang_compile(self, args: List[str]) -> str:
        """Compile a .drpl file to Python."""
        if not args:
            return "Usage: lang.compile <path/to/source.drpl>"
        path = args[0]
        content, msg = self.fs.read(path)
        if content is None:
            return msg
        compiler = DropletLangCompiler(self.engine)
        python_code = compiler.compile_file(content)
        return python_code

    def _cmd_droplet_list(self, args: List[str]) -> str:
        return f"Active droplets: {len(self.history)} in history"

    def _cmd_droplet_kill(self, args: List[str]) -> str:
        return "No active async droplets to kill."

    # ── High-Level API ──

    def process_intent(self, user_input: str) -> Droplet:
        """
        The main droplet loop:
          1. Build minimal context
          2. Ask engine to reason
          3. Execute the command
          4. Return the completed droplet
        """
        # Build context
        context = DropletContext(
            cwd=self.fs.cwd,
            last_command=self.history[-1].command if self.history else "",
            last_result=self.history[-1].result if self.history else "",
            system_state=f"FS has {len(self.fs.root.children)} top-level dirs, "
                         f"{len(self.processes)} processes running",
            user_intent=user_input,
        )

        # Reason → droplet
        droplet = self.engine.reason(context)

        # Execute
        droplet.result = self.execute(droplet.command)
        droplet.success = not droplet.result.startswith("Error")

        # Record
        self.session.droplet_count += 1
        self.history.append(droplet)

        return droplet

    def boot_message(self) -> str:
        """The boot sequence message."""
        return """
╔══════════════════════════════════════════════════════╗
║                                                      ║
║   🫧  DROPLET OS  🫧                                ║
║   the minimal reasoning operating system              ║
║                                                      ║
║   "Think once. Act once. That's all a droplet is."   ║
║                                                      ║
║   Kernel: droplet_os.py v0.1.0-alpha                 ║
║   FS:     droplet_fs.py (in-memory)                  ║
║   Engine: droplet_engine.py                          ║
║                                                      ║
║   Type anything. The droplet engine converts         ║
║   natural language into commands.                    ║
║   Type 'sys.help' for available commands.            ║
║                                                      ║
╚══════════════════════════════════════════════════════╝
"""
