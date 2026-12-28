# Epic: every session in the dashboard

See every Claude session on this PC in one page, read what each one is saying, and write back. First on the PC. The [phone view](phone-view.md) epic then opens the same page to Duncan's phone, and only his phone.

Keep the names and order here the same as in [roadmap.json](../roadmap.json). Duncan asked for this on 2026-12-28, with T3 Code as the example. The order is a proposal, and each feature gets its own design when it is picked.

## Where it starts from

- Sessions run in the Claude desktop app. To see what they are doing, Duncan opens them one by one.
- The [Builds dashboard](builds-dashboard.md) knows branches and features. It knows nothing about a running session.
- The [database](work-queue.md) will store which session worked on which feature. That lets this page put a session next to its feature.

## Features in order

| # | Feature | Why | Needs |
| --- | --- | --- | --- |
| 1 | Live agent status | A list of every session on this PC: its name, folder, feature, and whether it is working, waiting for Duncan or idle | Better with the database, which links a session to its feature |
| 2 | Read a session | Open a session and follow the conversation as it happens, without the desktop app | 1 |
| 3 | Write to a session | Send a message to a running session from the page | 2, and the trial below |
| 4 | Answer questions and approvals | When a session asks something or wants permission, answer it in the page | 2 |
| 5 | Start a session from the dashboard | Start new work, such as "build this approved feature", and talk to it from the page | 3 and 4 |

What to build first, across the tooling epics, is in [the order](work-queue.md#the-order-across-the-tooling-epics).

## How our server can do it

Checked on 2026-12-28 in Claude Code's own documentation. "Tried here" means it was also run on this PC.

| Job | How | Sure of it? |
| --- | --- | --- |
| List the sessions | `claude agents --json` gives each session's name, folder, ID and whether it is `busy`, `waiting` or `idle`, and what it waits for. It is the [supported way](https://code.claude.com/docs/en/agent-view#list-sessions-as-json) for another program to ask | **Tried here.** It listed all three sessions open in the desktop app |
| Know at once when something changes | [Hooks](https://code.claude.com/docs/en/hooks): Claude Code can call an address on our server when a prompt is sent, a tool runs, a permission is needed or a turn ends. The end of a turn includes the final message | Documented. [Hooks in the settings apply to the desktop app too](https://code.claude.com/docs/en/desktop#shared-configuration). Not tried |
| Read the conversation | The [Agent SDK](https://code.claude.com/docs/en/agent-sdk/sessions) has functions that list sessions and read their messages. The files behind them [change between versions](https://code.claude.com/docs/en/sessions#where-transcripts-are-stored), so we should not read those directly | Documented. Not tried. It would be the server's first added package |
| Write to a running session | Each session has an [inbox on this PC](https://code.claude.com/docs/en/cross-session-messaging#the-sessions-inbox-socket) that a script or hook can post to. An idle session starts a turn, and a busy one reads it between steps. Nothing goes through the internet | Partly. The inbox and its sign-in are documented, but the page doesn't give the format of the message itself. **Needs a trial** |
| Write with the command line | `claude -p --resume <session> "message"` continues a session as its next prompt ([docs](https://code.claude.com/docs/en/headless)). Duncan's first choice, asked for on 2026-12-28 | Documented for a session that is **not open anywhere**. For one open in a terminal or the desktop app, the docs [warn that messages can be lost](https://code.claude.com/docs/en/sessions), and don't say that the open window shows them. A session running in the background takes it as its next turn. **Needs a trial** |
| Answer a permission or a question | A [PermissionRequest hook](https://code.claude.com/docs/en/hooks#permissionrequest) can wait for our server's answer, then allow or deny. A question from Claude can be answered in a similar way | Documented. Not tried, including what the desktop app shows meanwhile |
| Start a session and own the chat | The server runs Claude Code itself, with [`claude -p`](https://code.claude.com/docs/en/headless) or the Agent SDK. The messages are then Duncan's own, and approvals come to our server | Documented. How it is billed on Duncan's plan is not confirmed |

**The main limit.** Claude is told that a message in the inbox came from another session, not from Duncan. It can ask for work, but it [never counts as his approval](https://code.claude.com/docs/en/cross-session-messaging#how-a-session-treats-an-incoming-message). So "merge it" sent this way may be refused. Feature 4 covers permission prompts, and a session started by our server (feature 5) has no such limit.

**The trial, before designing feature 3.** One throwaway session and a small script, to answer:

1. With `claude -p --resume` on a session that the desktop app has open and idle: does the app show the message, does the next message typed in the app still know about it, and is anything lost? The same after closing it in the app.
2. Does a message posted to the inbox arrive in a desktop app session, both idle and busy?
3. How does the desktop app show it, and does Claude act on a plain request?
4. Can a hook hold a permission prompt until our server answers, and can Duncan still answer in the app?

## Ways to get there

| Way | Good | Not so good |
| --- | --- | --- |
| **Build it into our dashboard** (proposed) | Sees the sessions already open in the desktop app, next to their features, builds and pictures. Stays on this PC | We build it. Writing to a session needs the trial first |
| Use [Remote Control](https://code.claude.com/docs/en/remote-control) | Works today with desktop app sessions, on a phone too, with alerts, pictures and approvals. Nothing to build | While it is on, the conversation is [stored on Anthropic's servers](https://code.claude.com/docs/en/remote-control#connection-and-security). It knows nothing of our features and builds |
| Move to T3 Code | A finished app for the PC, browser and phone. Free and open | It runs its own sessions. It can import a copy of recent conversations, but we found nothing that lets it follow sessions live in the desktop app. Two places to look instead of one |

Proposal: build our own in small steps, and use Remote Control until then. It also shows which parts Duncan really uses, so we build those first.

## Proposed rules

- **On this PC first.** Nothing here opens the server to another device. That is the phone epic's job.
- **Reading and writing are separate permissions.** A page or device can be allowed to read and not write.
- **Anyone who can write to a session can run anything on this PC.** So writing gets the strongest check we have.
- **Session keys are secrets.** The server may hold one in memory to deliver a message. It never saves, shows or logs it.
- **The page says who wrote each message:** Duncan in the app, Duncan from the dashboard, or another agent.
- **Never two writers in one conversation.** Running `claude --resume` on a session that is open elsewhere [can lose messages](https://code.claude.com/docs/en/sessions#branch-a-session). Use the inbox instead.
- **If Claude Code changes and a part stops working, the page says so** and links to the session. It never shows an old status as current.

## What others do

Read on 2026-12-28, from each project's own pages and code. None of them was installed. We take ideas, not code.

| Project | How it works | For us |
| --- | --- | --- |
| [T3 Code](https://github.com/pingdotgg/t3code) (MIT) | One server on the computer runs Claude Code, Codex and others, using your own plans. The desktop, browser and phone apps all show the same conversations. Works on Windows | The closest to what Duncan described. Ideas below |
| [CloudCLI](https://github.com/siteboon/claudecodeui) (AGPL 3.0) | A web page for Claude Code on your own computer. Finds all existing sessions in Claude's folder | The nearest to our plan for reading. Its licence is strict about reuse, so read it for ideas only |
| [Paseo](https://github.com/getpaseo/paseo) (Apache 2.0, by its readme) | A program on the computer, with phone, desktop, web and command line apps | Its [security page](https://github.com/getpaseo/paseo/blob/main/SECURITY.md) is a clear model. See the phone epic |
| [Happy](https://github.com/slopus/happy) (MIT) | Phone, web and desktop apps, with encrypted sync through a relay | A good reference for the phone |

Ideas worth taking from T3 Code:

- **The computer owns everything.** Each screen is only a window onto the server, so the PC and the phone always agree ([architecture](https://github.com/pingdotgg/t3code/blob/main/docs/internals/01_architecture.md)).
- **Save first, then act.** A message is saved in the database, then delivered, then marked as delivered. A crash loses nothing. Our database design already saves reports this way.
- **"The agent finished" and "the follow-up work finished" are two different things.** Show them apart, so nothing looks busy when it isn't.
- **A "needs you" mark** that stays until Duncan opens the session, and a way to set a finished session aside.
- **Each kind of agent sits behind one small adapter.** The rest of our code never asks "is this Claude?". That keeps Codex or others possible later.
- **Small commands for scripts:** start, send, show and list a conversation, and wait for the result ([outside agents](https://github.com/pingdotgg/t3code/blob/main/docs/user/outside-agents.md)). The queue's worker could use the same ones.

## To decide in the design

1. Is it fine to add the Agent SDK package to the server, for reading conversations?
2. How much of a conversation to show: messages only, or each tool call too? Proposal: messages, with tool calls folded.
3. Should a session started from the dashboard also open in the desktop app?
