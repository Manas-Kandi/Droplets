"""
Droplet FS — Virtual File System for Droplet OS.

A fully in-memory file system with Unix-like semantics.
Every operation is a droplet-compatible command.
The FS is the "disk" of Droplet OS — persistent for the session,
ephemeral by design (like a ramdisk).
"""

from dataclasses import dataclass, field
from typing import Optional, Dict, List, Tuple
from pathlib import PurePosixPath
import fnmatch


@dataclass
class INode:
    """A file system node — file or directory."""
    name: str
    is_dir: bool = False
    content: str = ""       # File content (empty for dirs)
    children: Dict[str, "INode"] = field(default_factory=dict)
    size: int = 0
    created_at: str = ""

    @property
    def type_str(self) -> str:
        return "📁" if self.is_dir else "📄"


class DropletFS:
    """
    Virtual file system for Droplet OS.

    Supports: mkdir, touch, rm, cat, echo (write), ls, cd, tree, grep, find, wc
    All paths are POSIX-style, rooted at /.
    """

    def __init__(self):
        self.root = INode(name="/", is_dir=True)
        self.cwd = "/"
        self._bootstrap()

    def _bootstrap(self):
        """Create the initial file system structure."""
        self.mkdir("/home")
        self.mkdir("/home/droplet")
        self.mkdir("/etc")
        self.mkdir("/tmp")
        self.mkdir("/var")
        self.mkdir("/var/log")
        self.mkdir("/bin")
        self.mkdir("/usr")
        self.mkdir("/usr/share")
        self.mkdir("/usr/share/droplets")

        # Create some system files
        self.write("/etc/hostname", "droplet-os")
        self.write("/etc/version", "Droplet OS v0.1.0-alpha")
        self.write("/etc/motd", """
╔══════════════════════════════════════════╗
║        🫧  DROPLET OS v0.1.0  🫧        ║
║   the minimal reasoning operating system ║
║   every action is a droplet              ║
║   think once. act once.                  ║
╚══════════════════════════════════════════╝
""")
        self.write("/home/droplet/README.txt",
                    "Welcome to your droplet home directory.\n"
                    "Create .drp files here to build droplet scripts.\n")
        self.write("/home/droplet/.profile",
                    "export PS1='🫧 '\n"
                    "export EDITOR=nano\n")

        # Sample droplet script
        self.write("/usr/share/droplets/hello.drp",
                    "# A simple droplet script\n"
                    "# Each line is a command executed as a droplet\n"
                    "echo 'Hello from Droplet OS!'\n"
                    "sys.info\n"
                    "fs.tree\n")

        self.write("/usr/share/droplets/syscheck.drp",
                    "# System health check droplet\n"
                    "sys.info\n"
                    "proc.list\n"
                    "fs.tree\n"
                    "echo 'System check complete.'\n")

    def resolve(self, path: str) -> Tuple[Optional[INode], str]:
        """Resolve a path to an INode. Returns (node, normalized_path)."""
        if not path:
            path = self.cwd

        # Handle relative vs absolute
        if path.startswith("/"):
            normalized = PurePosixPath(path)
        else:
            normalized = PurePosixPath(self.cwd) / path

        # Resolve . and .., skip root separator
        parts = []
        for p in normalized.parts:
            if p == "/":
                continue
            if p == "..":
                if parts:
                    parts.pop()
            elif p == ".":
                continue
            else:
                parts.append(p)

        if not parts:
            return self.root, "/"

        current = self.root
        traversed = []
        for part in parts:
            if not current.is_dir:
                return None, "/" + "/".join(traversed)
            if part not in current.children:
                return None, "/" + "/".join(traversed + [part])
            current = current.children[part]
            traversed.append(part)

        return current, "/" + "/".join(traversed)

    def _get_parent(self, path: str) -> Tuple[Optional[INode], str]:
        """Get the parent directory of a path."""
        parent_path = str(PurePosixPath(path).parent)
        if not parent_path or parent_path == ".":
            return self.root, "/"
        return self.resolve(parent_path)

    def mkdir(self, path: str) -> Tuple[bool, str]:
        """Create a directory. Returns (success, message)."""
        parent_path = str(PurePosixPath(path).parent)
        name = PurePosixPath(path).name

        parent, _ = self.resolve(parent_path)
        if parent is None:
            return False, f"mkdir: cannot create directory '{path}': No such file or directory"
        if not parent.is_dir:
            return False, f"mkdir: cannot create directory '{path}': Not a directory"
        if name in parent.children:
            return False, f"mkdir: cannot create directory '{path}': File exists"

        parent.children[name] = INode(name=name, is_dir=True)
        return True, f"Created directory: {path}"

    def touch(self, path: str) -> Tuple[bool, str]:
        """Create an empty file. Returns (success, message)."""
        parent_path = str(PurePosixPath(path).parent)
        name = PurePosixPath(path).name

        parent, _ = self.resolve(parent_path)
        if parent is None:
            return False, f"touch: cannot create file '{path}': No such file or directory"
        if not parent.is_dir:
            return False, f"touch: cannot create file '{path}': Not a directory"

        if name in parent.children:
            # File exists, update (no-op in our FS)
            return True, f"Touched: {path}"

        parent.children[name] = INode(name=name, is_dir=False, content="", size=0)
        return True, f"Created file: {path}"

    def write(self, path: str, content: str) -> Tuple[bool, str]:
        """Write content to a file (overwrite). Creates if not exists."""
        parent_path = str(PurePosixPath(path).parent)
        name = PurePosixPath(path).name

        parent, _ = self.resolve(parent_path)
        if parent is None:
            return False, f"write: cannot write to '{path}': No such directory"
        if not parent.is_dir:
            return False, f"write: cannot write to '{path}': Not a directory"

        if name in parent.children:
            node = parent.children[name]
            if node.is_dir:
                return False, f"write: '{path}': Is a directory"
            node.content = content
            node.size = len(content)
        else:
            parent.children[name] = INode(
                name=name, is_dir=False, content=content, size=len(content)
            )

        return True, f"Wrote {len(content)} bytes to {path}"

    def append(self, path: str, content: str) -> Tuple[bool, str]:
        """Append content to a file."""
        node, _ = self.resolve(path)
        if node is None:
            return self.write(path, content)
        if node.is_dir:
            return False, f"append: '{path}': Is a directory"
        node.content += content
        node.size = len(node.content)
        return True, f"Appended {len(content)} bytes to {path}"

    def read(self, path: str) -> Tuple[Optional[str], str]:
        """Read file content. Returns (content, message)."""
        node, normalized = self.resolve(path)
        if node is None:
            return None, f"cat: {path}: No such file or directory"
        if node.is_dir:
            return None, f"cat: {path}: Is a directory"
        return node.content, ""

    def rm(self, path: str, recursive: bool = False) -> Tuple[bool, str]:
        """Remove a file or directory."""
        node, normalized = self.resolve(path)
        if node is None:
            return False, f"rm: cannot remove '{path}': No such file or directory"
        if node.is_dir and not recursive:
            return False, f"rm: cannot remove '{path}': Is a directory"

        parent_path = str(PurePosixPath(normalized).parent)
        name = PurePosixPath(normalized).name
        parent, _ = self.resolve(parent_path)

        if parent and name in parent.children:
            del parent.children[name]
            return True, f"Removed: {path}"

        return False, f"rm: cannot remove '{path}'"

    def ls(self, path: str = "") -> List[INode]:
        """List directory contents."""
        if not path:
            path = self.cwd

        node, _ = self.resolve(path)
        if node is None:
            return []
        if not node.is_dir:
            return [node]

        children = list(node.children.values())
        children.sort(key=lambda n: (not n.is_dir, n.name))
        return children

    def tree(self, path: str = "", prefix: str = "", is_last: bool = True) -> str:
        """Generate a tree view of the file system."""
        if not path:
            path = self.cwd

        node, normalized = self.resolve(path)
        if node is None:
            return f"{path} [not found]"

        lines = []

        if prefix == "":
            lines.append(f"{node.type_str} {normalized}")

        children = sorted(node.children.values(), key=lambda n: (not n.is_dir, n.name))
        for i, child in enumerate(children):
            is_last_child = (i == len(children) - 1)
            connector = "└── " if is_last_child else "├── "
            lines.append(f"{prefix}{connector}{child.type_str} {child.name}")

            if child.is_dir and child.children:
                extension = "    " if is_last_child else "│   "
                lines.append(self.tree(
                    normalized + "/" + child.name,
                    prefix + extension,
                    is_last_child
                ))

        return "\n".join(lines)

    def grep(self, pattern: str, path: str = "") -> str:
        """Search for pattern in files."""
        results = []
        search_root = self.root
        if path:
            node, _ = self.resolve(path)
            if node:
                search_root = node

        def _search(node: INode, node_path: str):
            if node.is_dir:
                for child in node.children.values():
                    _search(child, node_path + "/" + child.name)
            else:
                if pattern.lower() in node.content.lower():
                    for i, line in enumerate(node.content.split("\n"), 1):
                        if pattern.lower() in line.lower():
                            results.append(f"{node_path}:{i}: {line.strip()}")

        _search(search_root, "")
        return "\n".join(results) if results else f"No matches for '{pattern}'"

    def find(self, pattern: str, path: str = "") -> str:
        """Find files matching a glob pattern."""
        results = []
        search_root = self.root
        if path:
            node, _ = self.resolve(path)
            if node:
                search_root = node

        def _find(node: INode, node_path: str):
            if fnmatch.fnmatch(node.name, pattern):
                results.append(node_path)
            if node.is_dir:
                for child in node.children.values():
                    _find(child, node_path + "/" + child.name)

        _find(search_root, "/")
        return "\n".join(results) if results else f"No files matching '{pattern}'"

    def wc(self, path: str) -> str:
        """Word/line/char count for a file."""
        node, normalized = self.resolve(path)
        if node is None:
            return f"wc: {path}: No such file or directory"
        if node.is_dir:
            return f"wc: {path}: Is a directory"

        lines = node.content.count("\n")
        words = len(node.content.split())
        chars = len(node.content)
        return f"  {lines}  {words}  {chars}  {path}"

    def cd(self, path: str) -> Tuple[bool, str]:
        """Change current working directory."""
        node, normalized = self.resolve(path)
        if node is None:
            return False, f"cd: {path}: No such file or directory"
        if not node.is_dir:
            return False, f"cd: {path}: Not a directory"
        self.cwd = normalized
        return True, f"Changed to {normalized}"
