# WTF for Windows CMD and PowerShell

Run commands normally, then ask Gemini about a failure or a silent success. Python 3.10+ and a Gemini API key are enough. No server, packages or startup changes.

## Start from any folder

If the debugger folder is on your Windows user PATH, you can launch it from any directory. Open a fresh CMD or PowerShell window and type `wtf on` or `enable.cmd`. Restart VS Code first if using its terminal. The assistant starts in your current folder. In an existing shell with an older PATH, use the full paths below.

At the monitored prompt, `wtf off` pauses capture and `exit` closes the session. Outside a session, bare `wtf` starts a new one with empty history. An older PowerShell function or CMD macro named `wtf` can override the launcher until you close that shell.

## Start in Command Prompt

From any project, run the launcher by path. It starts a prompt in your current directory. From the debugger folder just type `enable.cmd`.

```cmd
"C:\OneDrive\Desktop\VS-gpt\Tools\cli-debugger\enable.cmd"
git pushes origin mains
wtf
```

The deliberately invalid Git command is a harmless test. At the review prompt press **y** to send the displayed data to Gemini or **Enter** to cancel. If needed, enter the key at the hidden prompt. Both tools recognize GEMINI_API_KEY or GOOGLE_API_KEY. GEMINI_MODEL defaults to gemini-3.1-flash-lite. Provider quotas and charges may apply.

## Start in PowerShell

From any project, run this command to open the monitored CMD-style prompt in your current directory.

```powershell
& "C:\OneDrive\Desktop\VS-gpt\Tools\cli-debugger\enable.cmd"
```

From the debugger folder, `.\enable.cmd` also works. Wait for `[wtf on]`, then run your commands. Type `exit` to return to PowerShell.

### Optional PowerShell shortcut

To stay in native PowerShell, define this shortcut once per window.

```powershell
$fixScript = 'C:\OneDrive\Desktop\VS-gpt\Tools\cli-debugger\fix.py'
function wtf { python -B $fixScript @args }
wtf git --version
```

Prefix an external command with `wtf` to get help if it fails. This shortcut has no command history. For standalone `wtf`, `wtf explain` and `wtf fix`, use the monitored prompt above.

## At the [wtf on] prompt

| Type | Result |
| --- | --- |
| `wtf` | Explain the most recent nonzero exit, even after a later success |
| `wtf explain` | Explain the last command, including silent success |
| `wtf fix` | Suggest a correction for the last failure without executing it |
| `wtf ask how do I undo a local commit?` | Ask a standalone question |
| `wtf git` | Review local branch and file status in the current repository |
| `wtf off` | Clear captured records and pause capture |
| `wtf on` | Resume capture |
| `wtf help` | List commands |
| `exit` | Leave the assistant and return to your original shell |

Other text after `wtf` still runs as a command once, e.g. `wtf git status`. This explicit wrapper offers help immediately on failure, even when paused. Use `wtf ask` for questions. Never repeat a command with side effects just to get advice.

## Scope and privacy

Only this prompt captures commands. It keeps the latest command and latest failure in memory, each with up to 12,000 bytes of output, prioritizing stderr. No automatic API calls or assistant log files. Review previews carefully. Secret masking is best effort. Terminal scrollback and shell history can still contain sensitive text. Use a regular CMD window for sensitive work.

Each command runs in a fresh CMD process. Simple `cd`, `cd /d` and `set NAME=value` changes persist inside the session. Batch activation, aliases and other shell state may not persist. Child programs do not receive the two Gemini key variables. Capture can affect interactive apps, colors, output ordering and buffering. Use `exit` to return to your original shell.
