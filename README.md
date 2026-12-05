# copilot-agent-authoring-paths

There are three ways to build a Microsoft 365 Copilot declarative agent: **Agent Builder**, **Copilot Studio**
and **pro-code with the Microsoft 365 Agents Toolkit**. This repo builds the same agent on all three and
shows where each one stops.

[![CI](https://github.com/amritsc/copilot-agent-authoring-paths/actions/workflows/ci.yml/badge.svg)](https://github.com/amritsc/copilot-agent-authoring-paths/actions/workflows/ci.yml)

## Why this exists

One question comes up in nearly every Copilot extensibility conversation: *"Can a declarative agent
call our API?"* The honest answer is "it depends which tool you build it with". Agent Builder can't.
Copilot Studio can, through tools, connectors and MCP. A pro-code package can, through API plugins or MCP
plugins. People conflate the format with the tool, then pick the wrong one and re-platform two months later.

This repo makes the boundary concrete with one agent, **Azure Pricing Advisor**, which answers VM pricing
questions using live retail prices from [mcp-azure-pricing-server](https://github.com/amritsc/mcp-azure-pricing-server).

## What's here

| | |
| --- | --- |
| [**docs/AUTHORING-PATHS.md**](docs/AUTHORING-PATHS.md) | Capability matrix (knowledge, actions, MCP, auth, governance, ALM, licensing) and a "pick this when" guide. Every row is sourced and dated. |
| [docs/agent-builder-walkthrough.md](docs/agent-builder-walkthrough.md) | No-code build, and the exact point where it can't look up a price |
| [docs/copilot-studio-walkthrough.md](docs/copilot-studio-walkthrough.md) | Low-code build: MCP server as a tool, or the REST API as a custom connector |
| [`agents/mcp-plugin`](agents/mcp-plugin) | Pro-code agent whose action is an **MCP plugin** (`RemoteMCPServer`, pinned tools) |
| [`agents/rest-plugin`](agents/rest-plugin) | Pro-code agent whose action is a **REST API plugin** (OpenAPI 3.0, Adaptive Card, confirmation prompt) |
| [`src/agentpkg`](src/agentpkg) | Validator and packager: published JSON schemas plus cross-file checks, runnable with no tenant |
| [`src/pricing_api`](src/pricing_api) | The REST plugin's backend, a thin facade that calls the MCP server's tools in-process |

## Architecture

```mermaid
flowchart LR
    U[User in Microsoft 365 Copilot] --> DA

    subgraph Packages["App packages (this repo)"]
        DA[declarativeAgent.json<br/>v1.9: instructions, WebSearch, actions]
        MP[ai-plugin.json<br/>RemoteMCPServer + mcp-tools.json]
        RP[ai-plugin.json<br/>OpenApi + openapi.yaml]
    end

    DA -->|mcp-plugin variant| MP
    DA -->|rest-plugin variant| RP
    MP -->|Streamable HTTP| MCP[mcp-azure-pricing-server]
    RP -->|HTTPS| API[pricing_api<br/>FastAPI]
    API -->|in-process tool calls| MCP
    MCP --> AZ[(Azure Retail<br/>Prices API)]

    CS[Copilot Studio agent] -->|MCP tool| MCP
    AB[Agent Builder agent] -.->|no actions| X((stops here))
```

Both pro-code variants run on the same implementation: the REST facade calls the MCP server's tools
in-process. The two agents can't drift apart, and the only difference between them is the plugin route,
which is the thing being compared.

## Quickstart

### What runs without a tenant

Validation, packaging, the REST API and all tests:

```bash
git clone https://github.com/amritsc/copilot-agent-authoring-paths
cd copilot-agent-authoring-paths
uv sync

uv run pytest                                                   # validator, packager, API contract
uv run agentpkg validate agents/mcp-plugin agents/rest-plugin   # schema + cross-file checks
uv run agentpkg package agents/mcp-plugin agents/rest-plugin    # -> agents/*/appPackage/build/appPackage.dev.zip

AZURE_PRICING_OFFLINE=1 uv run uvicorn pricing_api.app:app      # REST API on sample data; docs at /docs
```

`agentpkg` resolves the project the way the toolkit's `zipAppPackage` step does: it substitutes
`${{VAR}}` from `env/.env.dev` and inlines `$[file('instruction.txt')]`. Then it checks every file
against the published schema for its declared version. After that come the checks a schema can't
express:

- Every referenced file exists, and nothing escapes `appPackage/`.
- Each plugin function matches a pinned MCP tool or an OpenAPI `operationId`, and no function is bound by two runtimes.
- MCP URLs are absolute https, never localhost (Copilot calls from the cloud), and OpenAPI `servers` are https.
- Icons are exactly 192×192 (color) and 32×32 (outline).
- No secrets are committed. Auth belongs in the plugin vault, referenced by `reference_id`.

Each error gives the file and a JSON pointer, e.g. `declarativeAgent.json#/capabilities/0`.

### What needs a tenant

Sideloading and chatting with the agent need a Microsoft 365 tenant where custom app upload and
Copilot are enabled, and users need a Copilot license or metered billing:

1. Deploy the backend the variant needs. For `mcp-plugin`, that's
   [mcp-azure-pricing-server](https://github.com/amritsc/mcp-azure-pricing-server) (Dockerfile included).
   For `rest-plugin`, it's `src/pricing_api`.
2. Put its public URL in `agents/<variant>/env/.env.dev` (`MCP_SERVER_URL` or `API_BASE_URL`).
3. Open `agents/<variant>` in VS Code with the Agents Toolkit, sign in, and run **Provision**.
   `m365agents.yml` registers the app, packages it and sideloads the agent.
4. Chat with **Azure Pricing Advisor-dev** at https://m365.cloud.microsoft/chat.

## Tradeoffs

- **Pinned MCP tools, not dynamic discovery.** A tool change then means a new package and a catalog
  review, which is the governance story you want for an agent other people rely on. Drift is handled
  by generating `mcp-tools.json` from the server and failing CI on any diff. The reasoning is in
  [AUTHORING-PATHS.md](docs/AUTHORING-PATHS.md#pinned-or-dynamic-mcp-tools).
- **Vendored schemas.** Schemas are copied in rather than fetched at validation time, so CI is
  deterministic and a schema bump is a reviewable diff. A weekly job reports when Microsoft publishes changes.
- **A hand-written OpenAPI 3.0 document.** FastAPI generates 3.1, and API plugins document 3.0 support.
  The YAML is the contract, and a test checks the implementation against it route by route and response by response.
- **Confirmation on `estimateMonthlyCost`.** Copilot asks before calling POST operations. The plugin keeps the
  prompt and gives it friendly text ("Nothing is created or changed"), instead of disguising a POST as a GET.
- **Mirroring the toolkit's resolution.** Validating raw files would fail on every `${{VAR}}`. Loosening the
  schema would hide real errors. Resolving first, the way the toolkit does, avoids both.
- **No WIQD project.** Work IQ Dev Tools (preview) is a newer pro-code CLI route. The manifests here are
  the same format, and the docs note where it fits.

## License

MIT. The vendored schemas in `schemas/` are © Microsoft, MIT-licensed. See [schemas/README.md](schemas/README.md).
