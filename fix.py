"""Opt-in Windows CMD assistant. Nothing is logged to disk."""
from dataclasses import dataclass
import locale
import os
import re
import subprocess
import sys
import threading

from llm import api_key, ask

LIMIT = 12000
HELP = """Run commands normally. Type one of these afterwards:
  wtf          Explain the most recent failed command
  wtf explain  Explain the last command, including a success
  wtf fix      Suggest a correction for the last failure
  wtf ask ...  Ask a terminal question
  wtf git      Review this repository's git status
  wtf off      Clear history and pause capture
  wtf on       Resume capture
  wtf help     Show this guide
  exit         Return to the original shell
Legacy: wtf PROGRAM ARGS runs PROGRAM once and offers help on failure."""


def redact(text):
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)
    text = re.sub(r"(?i)(https?://)[^/\s@]+@", r"\1[redacted]@", text)
    text = re.sub(r"(?i)\b(bearer|password|api[_-]?key|token|secret)[\s:=]+\S+",
                  r"\1 [redacted]", text)
    text = re.sub(r"(?:sk-|AIza|AQ\.|gh[pousr]_|github_pat_)[\w-]{10,}", "[redacted]", text)
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        key = os.getenv(name)
        if key:
            text = text.replace(key, "[redacted]")
    return text


def display(text):
    return "\n".join("".join(c for c in line if c.isprintable()) for line in text.splitlines())


@dataclass
class Record:
    command: str
    code: int
    output: str = ""

    def describe(self):
        return f"Command: {self.command}\nExit code: {self.code}\nOutput tail:\n{self.output}"


def consult(task, data):
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        print("Gemini skipped. Use an interactive terminal.", file=sys.stderr)
        return
    data = display(redact(data))
    print("--- Review what will be sent to Gemini ---", file=sys.stderr)
    print(data, file=sys.stderr)
    print("--- Check for secrets. Send to Gemini? [y/N] ", end="", flush=True, file=sys.stderr)
    if input().strip().lower() not in ("y", "yes"):
        print("Nothing sent.")
        return
    try:
        result = ask(api_key(), task + " User runs Windows CMD. Use concise plain text. "
                     "Avoid destructive steps. Never assume a branch or remote name.", data)
        print("AI: " + display(result), file=sys.stderr)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)


def child_env():
    env = os.environ.copy()
    for key in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        env.pop(key, None)
    return env


def decode(data):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode(locale.getpreferredencoding(False), errors="replace")


def stream(pipe, target, tail):
    with pipe:
        while chunk := pipe.read1(8192):
            target.buffer.write(chunk)
            target.buffer.flush()
            tail.extend(chunk)
            del tail[:-LIMIT]


def run(command, capture=True, direct=False):
    # Pass raw CMD text once. Never insert generated advice into this path.
    label = subprocess.list2cmdline(command) if direct else command
    if not capture:
        return Record(label, subprocess.call(command, shell=not direct, env=child_env()))
    try:
        process = subprocess.Popen(command, shell=not direct, env=child_env(),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as exc:
        print(exc, file=sys.stderr)
        return Record(label, 127, str(exc))
    out, err = bytearray(), bytearray()
    readers = [threading.Thread(target=stream, args=args, daemon=True) for args in
               [(process.stdout, sys.stdout, out), (process.stderr, sys.stderr, err)]]
    for reader in readers:
        reader.start()
    try:
        process.wait()
    except KeyboardInterrupt:
        # The foreground command receives the console Ctrl+C event too.
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait()
        raise
    finally:
        for reader in readers:
            reader.join(timeout=1)
    output = decode(out[-(LIMIT - len(err)):]) if len(err) < LIMIT else ""
    if err:
        output += "\n[stderr]\n" + decode(err)
    return Record(redact(label[:4096]), process.returncode, redact(output))


def git_review():
    try:
        status = subprocess.run(["git", "--no-optional-locks", "status", "--short", "--branch"],
                                capture_output=True, env=child_env(), timeout=15)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(exc)
        return
    if status.returncode:
        print(display(decode(status.stderr)).strip())
        return
    text = decode(status.stdout)
    if len(text) > LIMIT:
        text = text[:LIMIT] + "\n[truncated]"
    consult("Explain this git status, including branch, staged and unstaged changes "
            "and the safest useful next step. Do not infer file contents.", text)


class Session:
    def __init__(self):
        self.enabled = True
        self.last = self.failure = None

    def remember(self, record):
        if self.enabled:
            self.last = record
            if record.code:
                self.failure = record

    def assist(self, action):
        if action in ("on", "off"):
            self.enabled = action == "on"
            if not self.enabled:
                self.last = self.failure = None
            print("Capture enabled." if self.enabled else "Capture paused. History cleared.")
        elif action in ("help", "-h", "--help"):
            print(HELP)
        elif action == "git":
            git_review()
        elif action == "ask" or action.startswith("ask "):
            question = action[3:].strip()
            if question:
                consult("Answer the user's terminal question.", question)
            else:
                print("Example: wtf ask How do I undo a local commit and keep my changes?")
        elif action in ("", "fix", "explain"):
            record = self.last if action == "explain" else self.failure
            if record is None:
                print("Capture paused. Type wtf on." if not self.enabled else
                      "No matching command captured in this session yet.")
                return
            task = {"": "Give the likely cause and safe fix in one line.",
                    "explain": "Explain what the command did and what its exit code means. "
                               "Distinguish confirmed results from possible effects.",
                    "fix": "Suggest a corrected command and explain why. If uncertain, "
                           "recommend a diagnostic command first."}[action]
            consult(task, record.describe())
        else:
            # Backwards-compatible explicit wrapper, even while capture is off.
            record = run(action)
            self.remember(record)
            if record.code:
                consult("Give the likely cause and safe fix in one line.", record.describe())

    def handle(self, line):
        line = line.strip()
        if not line:
            return
        match = re.fullmatch(r"(?i)wtf(?:\s+(.*))?", line)
        if match:
            self.assist(match[1] or "")
            return
        # Each external command gets a fresh CMD. Keep simple directory and
        # environment changes in this process for the next command.
        change = re.fullmatch(r'(?i)(?:cd|chdir)(?:\s+(?:/d\s+)?(.+)|(\.\.|\\))', line)
        setting = re.fullmatch(r'(?i)set\s+"?([^=\s"/]+)=(.*?)"?', line)
        if change and not any(c in line for c in "&|<>"):
            try:
                os.chdir(os.path.expandvars((change[1] or change[2]).strip('"')))
                self.remember(Record(redact(line), 0))
            except OSError as exc:
                print(exc)
                self.remember(Record(redact(line), 1, redact(str(exc))))
        elif setting and not any(c in line for c in "&|<>"):
            name, value = setting.groups()
            if value:
                os.environ[name] = os.path.expandvars(value)
            else:
                os.environ.pop(name, None)
            self.remember(Record("set [hidden]", 0))
        else:
            self.remember(run(line, self.enabled))


def main(args):
    session = Session()
    if args == ["--session"]:
        print("CMD assistant ready. Type wtf help for commands or exit to leave.")
        while True:
            try:
                mode = "on" if session.enabled else "off"
                line = input(f"[wtf {mode}] {os.getcwd()}>")
                if line.strip().lower() == "exit":
                    return 0
                session.handle(line)
            except EOFError:
                return 0
            except KeyboardInterrupt:
                print()
            except (OSError, ValueError) as exc:
                print(exc, file=sys.stderr)
    if not args:
        print("Run enable.cmd first to capture commands in this window.")
        return 0
    if args[0] in ("ask", "help", "--help", "-h") or args == ["git"]:
        session.assist(" ".join(args))
        return 0
    record = run(args, direct=True)
    if record.code:
        consult("Give the likely cause and safe fix in one line.", record.describe())
    return record.code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
