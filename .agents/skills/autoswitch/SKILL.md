---
name: autoswitch
description: Explain how to start a new task under the local automatic agent handoff wrapper.
---

Explain how to start a new monitored session for the user's current project using `autoswitch`. It cannot attach to the current interactive session or transfer its conversation. If the user supplied a task, include it safely quoted in a copyable command; otherwise ask for the task or show a clearly labeled example. Use the current project directory and start with Codex unless the user specifies Claude. Tell the user to run the command in a terminal outside the current agent session. The wrapper switches only when it recognizes a usage-limit error, and the new agent receives saved output rather than the full session.
