# 🫧 Droplet OS

**The minimal reasoning operating system. Every action is a droplet.**

```
Think once. Act once. That's all a droplet is.
```

## The Idea

Large language models are powerful but slow. Long chains of reasoning eat tokens, time, and context windows. What if instead of asking an LLM to *think hard*, we asked it to *think fast*?

**A droplet is the smallest useful unit of LLM action:**

```
Natural Language → One-Sentence Thought → Single Command → Result
```

This is designed for **7B parameter local models**. A small model can't do 20-step reasoning chains reliably. But it CAN look at a few lines of context, think for one sentence, and output one command. That's a droplet.

The shell itself becomes the "operating system" — a virtualized environment with its own file system, process management, and droplet scripting. The terminal IS the OS.

## Architecture

```
┌─────────────────────────────────────────┐
│              dsh.py (Shell)             │  ← User types natural language
├─────────────────────────────────────────┤
│           droplet_os.py (Kernel)        │  ← Dispatches commands, manages state
├──────────────────┬──────────────────────┤
│  droplet_fs.py   │  droplet_engine.py   │
│  (Virtual FS)    │  (LLM Interface)     │
│                  │                      │
│  • In-memory FS  │  • Ollama backend    │
│  • Unix semantics│  • OpenAI backend    │
│  • Tree/grep/find│  • Mock backend      │
└──────────────────┴──────────────────────┘
```

## Quick Start

```bash
# Clone and run (no dependencies needed for mock mode)
python dsh.py

# With a local model via Ollama
ollama pull llama3.2:3b
python dsh.py --ollama --model llama3.2:3b

# With OpenAI
export OPENAI_API_KEY=your-key
pip install openai
python dsh.py --openai --model gpt-4o-mini
```

## What You Can Do

Type anything in natural language. The droplet engine converts it:

| You type | Droplet thinks | Executes |
|---|---|---|
| "show me what's here" | Listing current directory contents | `ls` |
| "make a folder called projects" | Creating directory projects | `mkdir projects` |
| "create a file named notes.txt" | Creating file notes.txt | `touch notes.txt` |
| "write hello world to greeting.txt" | Writing to greeting.txt | `echo 'hello world' > greeting.txt` |
| "what's in the config file" | Reading file config | `cat config` |
| "how's the system doing" | Checking system information | `sys.info` |
| "show me the file tree" | Showing file system tree | `fs.tree` |
| "search for TODO in all files" | Searching for TODO | `grep TODO` |
| "run the hello droplet script" | Running droplet script | `droplet.run hello.drp` |

## Shell Builtins

| Command | Description |
|---|---|
| `help` | Show available commands |
| `stats` | Show session and engine statistics |
| `history` | Show last 20 droplets |
| `toggle-thoughts` | Show/hide the LLM's thought process |
| `!<command>` | Execute a raw command (bypass LLM) |
| `exit` / `quit` | Shutdown Droplet OS |

## Droplet Scripts (.drp)

Droplet scripts are composable sequences of commands. Each line is executed as a droplet:

```bash
# /usr/share/droplets/hello.drp
echo 'Hello from Droplet OS!'
sys.info
fs.tree
```

Run with: `droplet.run /usr/share/droplets/hello.drp`

## The Philosophy

**Why 7B models?** They run on consumer hardware. A MacBook Air can run llama3.2:3b. No cloud, no API keys, no latency. The constraint isn't a limitation — it's the design.

**Why minimal reasoning?** Long chains of thought are brittle. Each step compounds error. A single-step droplet either works or it doesn't, and the result feeds cleanly into the next droplet. The shell maintains state, not the model.

**Why a virtual OS?** Real shell commands are dangerous. `rm -rf /` is catastrophic. Droplet OS commands operate on a virtual file system. You can experiment freely. The "operating system" metaphor also gives the LLM a consistent, predictable world model — much easier for a small model to reason about than an arbitrary Linux environment.

## Backends

- **Mock** (default): Pattern-matching engine. No LLM required. Good for demos and testing the OS concepts.
- **Ollama**: Local inference via Ollama. Run `ollama pull llama3.2:3b` first.
- **OpenAI**: Cloud API. Set `OPENAI_API_KEY`. Useful for comparing small local models against large ones.

## Future Directions

- **Droplet pipelines**: Chain droplets with pipes (`|`)
- **Persistent sessions**: Save/restore the virtual FS to disk
- **Multi-model droplets**: Route different intents to different sized models
- **Droplet marketplace**: Share and discover .drp scripts
- **Visual droplet builder**: A TUI for composing droplet workflows
- **Droplet daemon**: Background droplets that watch files and react to changes

## License

MIT
