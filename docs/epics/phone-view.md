# Epic: the dashboard on a phone

See and talk to every session from Duncan's phone, and only his phone, at home or away. It opens the [Builds dashboard](builds-dashboard.md) and the [sessions page](agent-sessions.md) to the phone, with data from the [database](work-queue.md). The sessions page is built and used on the PC first.

Keep the names and order here the same as in [roadmap.json](../roadmap.json). Duncan asked for the epic on 2026-12-27, and on 2026-12-28 for chat with the sessions, from his phone only. The order is a proposal, and each feature gets its own design when it is picked.

## Where it starts from

- The docs server answers only on this PC, and refuses any other address. That is on purpose: its buttons build code, run tests and start the game.
- The page gets the key for those buttons from the server itself. So whoever can open the page can press them, and opening it to a phone needs a real check of who is asking.
- The dashboard is laid out for a wide screen.
- Alerts work only while a docs tab is open on the PC.

## Features in order

| # | Feature | Why | Needs |
| --- | --- | --- | --- |
| 1 | Private access from the phone | Open the dashboard on the phone, at home or away, and nobody else can. View only | |
| 2 | Phone pages | The board, each feature and its pages, readable on a small screen, with an icon on the home screen | 1. Better with the Kanban board |
| 3 | Chat, answer and queue from the phone | Read and write to any session, answer what is blocked, and queue the next feature | 1 and 2, and [writing to a session](agent-sessions.md) on the PC |
| 4 | Alerts on the phone | Know when something is ready for review or blocked, with no page open | 1, and a choice of how they are sent |
| 5 | Session updates with screenshots | A feed for each branch: what changed, what is next, and pictures | 1, and the database |

What to build first, across the tooling epics, is in [the order](work-queue.md#the-order-across-the-tooling-epics).

## Proposed rules

- **Never on the public internet.** Only Duncan's phone can reach it. His other devices can't, unless he adds them.
- **A phone is added from the PC, once.** Nothing on the phone or the internet can add another.
- **View only first.** Each action is allowed on the phone one by one. Chat comes last, because whoever can write to a session can run anything on the PC.
- **A lost phone is cut off from the PC** with one button, at once.
- **Short alerts.** They pass through Apple or Google, so they name the feature and what is needed, with no code or pictures.

## Proposed: how the phone reaches the PC

| Way | Good | Not so good |
| --- | --- | --- |
| **[Tailscale Serve](https://tailscale.com/kb/1312/serve)** (proposed) | A private network between Duncan's devices. Our server keeps listening only on this PC, gets a secure web address, and is told which account is asking. [Free for personal use](https://tailscale.com/pricing) | An app and an account on the PC and the phone. The free plan is for non-commercial use, which matters if the game is sold |
| Same Wi-Fi only | Nothing to install | Home only, no secure address, and we write the whole login |
| Our own relay on the internet | Works anywhere with no app | A public server to pay for, secure and keep up to date |

## Only Duncan's phone: three locks

A private network alone is not enough. It says which account is asking, not which device. So there are three locks, and each one works if another fails:

1. **The network lets in one phone.** In Tailscale, turn on [device approval](https://tailscale.com/kb/1099/device-approval), so a new device waits until Duncan approves it. Then [a rule](https://tailscale.com/kb/1337/policy-syntax) allows only the phone's own address to reach this one page on the PC.
2. **Our server knows the phone.** The PC shows a QR code that works once and for a few minutes. The phone scans it and gets its own key. The PC lists the phone, when it was last used, and a button to remove it.
3. **The phone's key allows only some things.** Reading, answering, and writing to a session are separate. Nothing on the phone can widen them.

**A trap in our own server.** Today it trusts anything that comes from this PC. Tailscale Serve passes the phone's requests on from this PC, so they would look local and get every button. The design must treat them as coming from the phone, with the least rights, and the tests must prove it. Never turn on Tailscale Funnel, which does put a page on the public internet.

## Until it is built: Remote Control

Claude Code's [Remote Control](https://code.claude.com/docs/en/remote-control) does much of this today. In a desktop app session, type `/remote-control`, and it appears in the Claude app on the phone. It can also be turned on [for every new session](https://code.claude.com/docs/en/desktop#control-which-sessions-appear-on-your-other-devices). The PC opens nothing to the internet, and has to stay on.

- **Phone only:** turn on [trusted devices](https://code.claude.com/docs/en/remote-control#trusted-devices) in the Claude account, so that only a device Duncan has verified can open these sessions.
- **Alerts:** the Claude app can tell the phone when a session finishes or needs a decision.
- **The cost:** while it is on, the conversation is stored on Anthropic's servers. Ours would stay on the PC.

The earlier proposal was to leave all chat to Remote Control. Duncan wants it in our own page, so now it covers the time until then, and is the fallback if [writing to a session](agent-sessions.md) turns out not to work well.

## What others do

Read on 2026-12-27 and 28, from each project's own pages. We take ideas, not code. The tools for chatting with sessions are compared in [the sessions epic](agent-sessions.md#what-others-do).

| Project | How it works | For us |
| --- | --- | --- |
| [T3 Code](https://github.com/pingdotgg/t3code) (MIT) | Reaches the computer over the home network, Tailscale or [its own service](https://github.com/pingdotgg/t3code/blob/main/docs/user/remote-access.md). A phone pairs with a one-time link or QR code, and stays signed in until it is unused for 30 days | Take the pairing, the list of devices with a remove button, and [rights that can only get narrower](https://github.com/pingdotgg/t3code/blob/main/docs/internals/04_environment-auth.md) |
| | A new device on the account can connect by default. Approval is a setting. Its [security page](https://github.com/pingdotgg/t3code/blob/main/SECURITY.md) says a fully paired device can do all that the computer's user can | Ours asks for approval always |
| | Alerts with the app closed [need its own service](https://github.com/pingdotgg/t3code/blob/main/docs/user/mobile-notifications.md). Tailscale alone is not enough | Alerts are a separate choice from how the phone connects |
| [Paseo](https://github.com/getpaseo/paseo) (Apache 2.0, by its readme) | The computer connects out to a relay that [can't read the messages](https://github.com/getpaseo/paseo/blob/main/SECURITY.md). The QR code carries the key, and a password can be added | If Tailscale is not acceptable, this is the design to study for a relay |
| [Localix Code](https://github.com/localixai/localix-code) (MIT) | A small program on the computer connects out to [the maker's relay](https://localix.ai/code/docs/relay), and the phone joins it there. The content is encrypted, but the relay sees the account, devices and times | Its program is for macOS and Linux, so it doesn't suit this PC. Running our own relay has no guide yet |
| | By default, a device signed in to the account gets everything on the computer, a terminal included, without a question ([security page](https://localix.ai/code/docs/security)) | Duncan's caution is fair. Ours starts with view only, and adds a new phone only from the PC |
| [Happy](https://github.com/slopus/happy) (MIT) | Wraps Claude Code on the computer, with a phone app and encrypted sync through a relay, and alerts sent through Apple and Google | Look at its alerts before designing ours |
| [ntfy](https://docs.ntfy.sh/) | Sends alerts to a phone, and can run on our own PC | One option for feature 4. The other is alerts from our own page, which on an iPhone needs the page [added to the home screen](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/) |

## To decide in the design

1. iPhone or Android? It decides how alerts work.
2. Is Tailscale acceptable, with an account and an app on both devices?
3. Which actions should the phone have at first, beyond viewing? Proposal: answering a question, then writing to a session.
4. Should the phone ask for a fingerprint or face before it can write to a session? Proposal: yes.
