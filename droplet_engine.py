"""
Droplet Engine — The minimal reasoning core.

Philosophy: A 7B model can't do long chain-of-thought. But it CAN:
  1. Look at current state (a few lines of context)
  2. Think for exactly one sentence
  3. Produce exactly one command

This is the "droplet" — the smallest useful unit of LLM action.
Each droplet is:  THOUGHT → COMMAND → RESULT

Supports multiple backends:
  - ollama (local models via Ollama)
  - mock (deterministic fallback for testing/demos)
  - openai (for comparison with larger models)
"""

import json
import subprocess
import os
import re
from dataclasses import dataclass, field
from typing import Optional, Callable
from enum import Enum


class Backend(Enum):
    OLLAMA = "ollama"
    MOCK = "mock"
    OPENAI = "openai"


@dataclass
class Droplet:
    """A single droplet — the atomic unit of Droplet OS."""
    thought: str          # One-sentence reasoning
    command: str          # The command to execute
    result: str = ""      # Command output
    success: bool = True  # Did it work?
    latency_ms: float = 0 # How fast was the LLM?


@dataclass
class DropletContext:
    """The minimal context a droplet needs to reason."""
    cwd: str = "/"
    last_command: str = ""
    last_result: str = ""
    system_state: str = ""  # Brief summary of relevant state
    user_intent: str = ""   # What the user wants to do


SYSTEM_PROMPT = """You are Droplet, a minimal reasoning agent for a terminal operating system.
Your job: look at the current state, think ONE sentence, output ONE shell command.

RULES:
1. Think for exactly ONE sentence. No more.
2. Output exactly ONE command that can run in a Unix shell.
3. Be direct. No explanations beyond the thought.
4. Commands must be safe and non-destructive.

OUTPUT FORMAT (strict JSON):
{"thought": "one sentence reasoning here", "command": "the exact shell command"}

AVAILABLE COMMANDS IN DROPLET OS:
- ls, cd, mkdir, touch, rm, cat, echo, grep, find, wc, sort, head, tail
- droplet.run <file.drp>  (run a droplet script)
- droplet.list             (list running droplets)
- droplet.kill <id>        (stop a droplet)
- sys.info                  (system information)
- sys.help                  (show help)
- fs.read <path>            (read a file)
- fs.write <path> <content> (write to a file)
- fs.tree                   (show file system tree)
- proc.list                 (list virtual processes)
- proc.spawn <name> <cmd>   (spawn a virtual process)

You are running inside Droplet OS, a virtual operating system.
The user types natural language. You convert it to commands.
"""


class DropletEngine:
    """
    The reasoning core. Takes context, produces a droplet.

    Designed for 7B models: context is kept minimal, prompts are
    structured for single-shot command generation.
    """

    def __init__(
        self,
        backend: Backend = Backend.MOCK,
        model: str = "llama3.2:3b",
        temperature: float = 0.1,
        max_tokens: int = 128,
    ):
        self.backend = backend
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.droplet_count = 0
        self.total_latency_ms = 0.0

    def reason(self, context: DropletContext) -> Droplet:
        """Generate a single droplet from context."""
        self.droplet_count += 1

        if self.backend == Backend.OLLAMA:
            return self._reason_ollama(context)
        elif self.backend == Backend.OPENAI:
            return self._reason_openai(context)
        else:
            return self._reason_mock(context)

    def _build_prompt(self, context: DropletContext) -> str:
        """Build a minimal prompt optimized for small models."""
        parts = []

        if context.system_state:
            parts.append(f"SYSTEM STATE: {context.system_state}")
        parts.append(f"CURRENT DIRECTORY: {context.cwd}")
        if context.last_command:
            parts.append(f"LAST COMMAND: {context.last_command}")
        if context.last_result:
            # Truncate long results for small context windows
            result_preview = context.last_result[:200]
            parts.append(f"LAST RESULT: {result_preview}")
        parts.append(f"USER INTENT: {context.user_intent}")
        parts.append("OUTPUT:")

        return "\n".join(parts)

    def _parse_response(self, response: str) -> tuple[str, str]:
        """Parse the LLM response into (thought, command)."""
        # Try JSON first
        try:
            # Find JSON in the response
            json_match = re.search(r'\{[^}]+\}', response)
            if json_match:
                data = json.loads(json_match.group())
                return data.get("thought", ""), data.get("command", "")
        except json.JSONDecodeError:
            pass

        # Fallback: try to split on newlines
        lines = response.strip().split("\n")
        thought = ""
        command = ""

        for line in lines:
            line = line.strip()
            if line.lower().startswith("thought:") or line.lower().startswith("think:"):
                thought = line.split(":", 1)[1].strip()
            elif line.lower().startswith("command:") or line.lower().startswith("cmd:"):
                command = line.split(":", 1)[1].strip()

        if not command and lines:
            # Last non-empty line is probably the command
            for line in reversed(lines):
                line = line.strip()
                if line and not line.startswith(("#", "//")):
                    command = line
                    break

        return thought, command

    def _reason_ollama(self, context: DropletContext) -> Droplet:
        """Use Ollama for local model inference."""
        import time
        start = time.time()

        prompt = self._build_prompt(context)

        try:
            result = subprocess.run(
                [
                    "ollama", "run", self.model,
                    SYSTEM_PROMPT + "\n\n" + prompt,
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            response = result.stdout.strip()
            thought, command = self._parse_response(response)
        except FileNotFoundError:
            thought = "Ollama not installed, falling back to mock"
            command = "echo 'Install Ollama: curl -fsSL https://ollama.ai/install.sh | sh'"
        except subprocess.TimeoutExpired:
            thought = "Model took too long to respond"
            command = "echo 'Error: model timeout'"
        except Exception as e:
            thought = f"Error: {e}"
            command = "echo 'Droplet engine error'"

        latency = (time.time() - start) * 1000
        self.total_latency_ms += latency

        return Droplet(
            thought=thought,
            command=command,
            latency_ms=latency,
        )

    def _reason_openai(self, context: DropletContext) -> Droplet:
        """Use OpenAI API (for comparison with larger models)."""
        import time
        start = time.time()

        try:
            from openai import OpenAI
            client = OpenAI()
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": self._build_prompt(context)},
                ],
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            text = response.choices[0].message.content
            thought, command = self._parse_response(text)
        except ImportError:
            thought = "OpenAI package not installed"
            command = "echo 'Install: pip install openai'"
        except Exception as e:
            thought = f"API error: {e}"
            command = "echo 'OpenAI API error'"

        latency = (time.time() - start) * 1000
        self.total_latency_ms += latency

        return Droplet(
            thought=thought,
            command=command,
            latency_ms=latency,
        )

    def _reason_mock(self, context: DropletContext) -> Droplet:
        """
        Deterministic mock reasoning for demos and testing.
        Maps natural language intents to commands without an LLM.
        This is what makes the system usable even without a local model.
        """
        intent = context.user_intent.lower().strip()

        # Pattern matching for common intents
        # Patterns use re.search (not match) so they work anywhere in the input.
        # Order matters: more specific patterns first.
        patterns = [
            # Create directory (must come before create file)
            (r"(create|make|mkdir)\s+(a\s+)?(new\s+)?(dir|directory|folder)\s+(called\s+|named\s+)?(.+)",
             lambda m: (f"Creating directory {m.group(6)}", f"mkdir {m.group(6)}")),

            # Create file
            (r"(create|make|touch|new)\s+(a\s+)?(new\s+)?(file\s+)?(called\s+|named\s+)?(.+)",
             lambda m: (f"Creating file {m.group(6)}", f"touch {m.group(6)}")),

            # Write to file
            (r"(write|echo)\s+(.+?)\s+(to|into|>)\s+(.+)",
             lambda m: (f"Writing to {m.group(4)}", f"echo '{m.group(2)}' > {m.group(4)}")),

            # Navigation
            (r"(go to|cd|change directory|navigate to)\s+(.+)",
             lambda m: (f"Navigating to {m.group(2)}", f"cd {m.group(2)}")),

            # List files
            (r"(list|show|ls|what('s| is) (in|here)|dir)",
             lambda m: ("Listing current directory contents", "ls")),

            # Read file
            (r"(read|show|cat|display|view)\s+(file\s+)?(.+)",
             lambda m: (f"Reading file {m.group(3)}", f"cat {m.group(3)}")),

            # Remove
            (r"(remove|delete|rm)\s+(.+)",
             lambda m: (f"Removing {m.group(2)}", f"rm {m.group(2)}")),

            # Grep / search
            (r"(search|find|grep)\s+(for\s+)?(.+?)\s+(in\s+)?(.+)",
             lambda m: (f"Searching for '{m.group(3)}' in {m.group(5)}", f"grep {m.group(3)} {m.group(5)}")),

            # Run droplet script
            (r"(run|execute)\s+(droplet|script|drp)\s+(.+)",
             lambda m: (f"Running droplet script {m.group(3)}", f"droplet.run {m.group(3)}")),

            # Spawn process
            (r"(spawn|start|run|launch)\s+(a\s+)?(process\s+)?(.+)",
             lambda m: (f"Spawning process {m.group(4)}", f"proc.spawn {m.group(4)}")),

            # Count / wc
            (r"(count|wc|words|lines)\s+(in\s+)?(.+)",
             lambda m: (f"Counting in {m.group(3)}", f"wc {m.group(3)}")),

            # System info (search anywhere)
            (r"\b(sys\.info|system info|system status|how('s| is) (the )?system)",
             lambda m: ("Checking system information", "sys.info")),

            # File system tree
            (r"\b(tree|structure|hierarchy|layout)\b",
             lambda m: ("Showing file system tree", "fs.tree")),

            # Process list
            (r"\b(process(es)?|proc\.list|ps)\b",
             lambda m: ("Listing virtual processes", "proc.list")),

            # Help
            (r"\b(help|what can you do|\?)\b",
             lambda m: ("Showing available commands", "sys.help")),

            # Clear
            (r"\b(clear|cls)\b",
             lambda m: ("Clearing the screen", "clear")),

            # Greeting
            (r"^(hi|hello|hey|greet)\b",
             lambda m: ("Greeting the user", "echo 'Hello! Welcome to Droplet OS. Type sys.help for commands.'")),

            # Whoami
            (r"\b(who am i|whoami)\b",
             lambda m: ("Identifying current user", "echo 'droplet-user@droplet-os'")),

            # Date/time
            (r"\b(date|time|when|now)\b",
             lambda m: ("Checking current time", "date")),
        ]

        import re as re_module
        for pattern, handler in patterns:
            match = re_module.search(pattern, intent)
            if match:
                thought, command = handler(match)
                return Droplet(
                    thought=thought,
                    command=command,
                    latency_ms=0.5,  # Mock is instant
                )

        # Default: echo the intent as a reminder
        return Droplet(
            thought=f"Interpreting: {context.user_intent[:60]}",
            command=f"echo 'Droplet received: {context.user_intent[:80]}'",
            latency_ms=0.5,
        )

    @property
    def avg_latency_ms(self) -> float:
        if self.droplet_count == 0:
            return 0.0
        return self.total_latency_ms / self.droplet_count

    def stats(self) -> dict:
        return {
            "droplets_generated": self.droplet_count,
            "total_latency_ms": self.total_latency_ms,
            "avg_latency_ms": self.avg_latency_ms,
            "backend": self.backend.value,
            "model": self.model,
        }
