# Akinakes

Akinakes is a production multi-agent orchestration platform: a message bus, a governance layer,
and a set of small FastAPI microservices that let autonomous agents collaborate on real work —
writing and editing documents, running experiments, coordinating multi-step tasks — under
human-in-the-loop oversight, with every step traceable end to end.

This repository is a curated architecture excerpt from the private production codebase (491+
commits, 10 development phases, 641 automated tests, 48 registered agents at last count). It
contains the orchestration engine itself — the bus, governance, and platform services — with the
business-specific agent implementations, deployment configuration, and integration adapters for
the products actually built on top of it left out. It's meant to be read as an architecture
reference, not deployed as a turnkey product.

## Why it's built this way

Most "multi-agent framework" code you'll find either hides orchestration behind a black-box
runner, or has no real answer for "what happens when an agent is about to do something
consequential." Akinakes was built around two constraints instead:

- **Every message is traceable.** Every request, execution step, and resulting document change
  carries a chain ID, so a human can walk backwards from any output to the exact sequence of
  agent messages that produced it.
- **Autonomy is a dial, not a switch.** Every skill an agent can execute declares its own
  autonomy level — from fully manual (a human must approve every invocation) up to fully
  autonomous sandboxed execution — rather than the whole system running under one blanket
  "human in the loop: yes/no" flag.

## Architecture

| Component | What it does |
| --- | --- |
| [`agent_bus/`](agent_bus/) | The message bus: agents publish messages, the bus matches them to capable agents by capability-based routing, and delivers them. Every message is persisted and queryable by chain ID. |
| [`agent_lib/`](agent_lib/) | The client SDK agents use to talk to the bus: `AgentBusClient`, the `AgentLoop` run loop, message/agent builders, skill loading and matching, and an LLM adapter layer (ships with a generic OpenAI-compatible adapter). |
| [`platform/human_gate/`](platform/human_gate/) | Parks execution chains pending human approval when a skill's declared autonomy level requires it, and resumes them once approved. |
| [`platform/skill_registry/`](platform/skill_registry/) | The catalog of execution primitives agents can invoke — each with a declared input/output schema, required permissions, autonomy level, and audit requirements. |
| [`platform/agent_registry/`](platform/agent_registry/) | Tracks which agents exist, their declared capabilities, and their current status. |
| [`platform/agent_box/`](platform/agent_box/) | Sandboxed lifecycle management for agent processes (start/stop/status), including Docker-backed isolation. |
| [`platform/acl_service/`](platform/acl_service/) | Access-control checks — which subject can do what to which resource. |
| [`platform/document_service/`](platform/document_service/) | The shared "living document" layer: versioned, structured documents with sections, edits, bindings, and tags linked back to the agents and decisions that produced them. |
| [`platform/chat_gateway/`](platform/chat_gateway/) | An example agent that bridges human chat messages onto the bus — a reference for how a real agent consumes `agent_lib`. |
| [`tests/`](tests/) | A sample of the automated test suite (Phase 1: acceptance, integration, Human Gate, and Skill Registry tests) — a representative slice of the full 641-test suite the production system runs on every change. |

## What's intentionally not here

The private codebase includes concrete agent implementations built on top of this engine (writer
agents, planner agents, research agents, and more — see `agent_lib`'s `actions/` package for the
extension point they hook into), a specific LLM backend adapter, voice/STT/TTS integration,
several more platform services tied directly to the commercial products built on Akinakes, and
all deployment/ops tooling. Those are excluded here because they're either proprietary business
logic or contain infrastructure specifics that don't belong in a public reference.

## Running it

Each service under `agent_bus/` and `platform/*/` is an independent FastAPI app with its own
`requirements.txt` and `Dockerfile` — install its dependencies and run it with `uvicorn main:app`.
Services that depend on `agent_lib` (`platform/human_gate`, `platform/chat_gateway`) need it on
`PYTHONPATH`. There's no single docker-compose here (the production one wires in the excluded
services too) — treat this as source to read, adapt, and wire up yourself rather than a
one-command deploy.

## License

MIT — see [LICENSE](LICENSE).
