# Authoring paths for Microsoft 365 Copilot declarative agents

> **Checked against Microsoft Learn on 2026-12-05.** This area changes monthly. Every row cites the
> page it came from, along with that page's own last-updated date. If a row matters to a decision,
> re-check the source before relying on it.

"Declarative agent" is a **format**: a manifest that configures Copilot's own orchestrator and models
with instructions, knowledge, capabilities and actions. Several tools produce that format, and they
differ mainly in **how far each one lets you go**. The most common confusion is treating "Agent
Builder can't call my API" as "declarative agents can't call APIs". The format can. That
particular tool can't.

## Capability matrix

| | Agent Builder (in Copilot) | Copilot Studio | Agents Toolkit / pro-code |
| --- | --- | --- | --- |
| **Who it's for** | Business users, no code | Makers, low-code, Power Platform | Developers |
| **Where you author** | Natural-language and form configuration in Microsoft 365 Copilot [1] | Copilot Studio web app [2] | Manifest files in VS Code or CLI, in source control [3] |
| **Instructions & conversation starters** | Yes | Yes | Yes, the full schema (DA manifest v1.9) [4] |
| **Knowledge** | SharePoint, Copilot connectors, web content, up to 50 OneDrive files [1][5] | Knowledge sources supported by the Copilot Studio experience [2] | Every capability in the schema: `OneDriveAndSharePoint`, `GraphConnectors`, `WebSearch` (site-scoped), `Email`, `TeamsMessages`, `People`, `Meetings`, `Dataverse`, `Fabric`, … [4] |
| **Actions that call external services** | **No.** Copy the agent to Copilot Studio, or use a pro-code route [1] | Yes: tools, Power Platform connectors, custom connectors from OpenAPI, workflows [2][6] | Yes: **API plugins** (OpenAPI) and **MCP plugins** (`RemoteMCPServer`, plugin manifest v2.4) [7] |
| **MCP servers** | No | Yes, Streamable HTTP only; SSE isn't supported since Aug 2025 [6] | Yes, with tools pinned in the package or discovered at runtime [7][8] |
| **Auth to your service** | n/a | None, API key, OAuth 2.0 (incl. dynamic client registration) [6] | `None`, `OAuthPluginVault`, `ApiKeyPluginVault` (secrets stay in the vault; the package holds only a `reference_id`) [7]; the toolkit's MCP flow also offers Entra SSO [9] |
| **Governance** | Microsoft 365 agent controls plus data-source permissions [2] | Power Platform environments and connector DLP. **DLP applies to MCP servers too** [2][6] | Microsoft 365 admin center app and agent controls; the package goes through the tenant catalog [3] |
| **Lifecycle / ALM** | Configure, test, share, submit to org catalog [2] | Environments, ALM, deployment, analytics [2] | Git, env files, CI. Toolkit `provision` / `publish`; WIQD (preview) adds a CLI lifecycle [3] |
| **Sharing** | Users, groups, teams; org catalog with admin approval [1][5] | Through the channels the agent is published to [2] | Sideload for yourself or shared scope; tenant catalog via `publish` [3] |
| **Builder needs** | Microsoft 365 Copilot | Copilot Studio license [3] | Custom app upload enabled in the tenant [9] |
| **End users need** | A Microsoft 365 Copilot license or metered billing for full capabilities. Without either, users get limited capabilities. This applies to every path [3] | ← | ← |

Two limits apply whatever the path:

- Plugins (API or MCP) run **only as actions inside declarative agents**, not in Copilot chat on their
  own [10].
- Agent Builder agents can't be used in Teams group or 1:1 chats, and don't run on mobile [1].

## Pick this when

**Agent Builder** fits when the agent answers questions from content your organization already has
in Microsoft 365, the audience is you or a team, and nothing has to call a system outside Microsoft 365.
For example, an onboarding agent over a SharePoint site. Once you need an action, copy the agent to Copilot
Studio. Don't try to bend Agent Builder.

**Copilot Studio** fits when the agent needs actions or workflows (approvals, tickets, writes to a line-of-business
system), the people building it work in Power Platform, or you need environments and DLP-governed
connectors. It's also the lowest-effort way to put an existing MCP server in front of users: paste the
URL and pick an auth type.

**Agents Toolkit (pro-code)** fits when the agent must live in source control with code review and CI,
you need a capability or schema feature the managed tools don't expose yet (pro-code gets new schema
versions first), or you're shipping an API or MCP plugin that a development team owns. It's also the path
for ISVs distributing through the store.

**Moving between paths:** Agent Builder → Copilot Studio is a supported copy [1]. Going to pro-code
means re-creating the manifest, and the knowledge and instructions carry over as text.

## Same agent, three ways

This repo builds one agent, **Azure Pricing Advisor**, on every path, so the differences are concrete:

| Path | Where | What you get |
| --- | --- | --- |
| Agent Builder | [docs/agent-builder-walkthrough.md](agent-builder-walkthrough.md) | Explains pricing models from Microsoft Learn, but **can't look up a price**. That gap is the point of the exercise. |
| Copilot Studio | [docs/copilot-studio-walkthrough.md](copilot-studio-walkthrough.md) | Real prices through the MCP server, or the REST API via a custom connector |
| Pro-code, MCP plugin | [`agents/mcp-plugin`](../agents/mcp-plugin) | `RemoteMCPServer` runtime with pinned tools from [mcp-azure-pricing-server](https://github.com/amritsc/mcp-azure-pricing-server) |
| Pro-code, API plugin | [`agents/rest-plugin`](../agents/rest-plugin) | OpenAPI runtime, an Adaptive Card for region results, and a confirmation prompt on the POST |

## Pinned or dynamic MCP tools

An MCP plugin can either pin its tool definitions in the package (`mcp_tool_description`) or leave
them out, so Copilot calls `tools/list` at runtime [7][8]. Dynamic discovery is the default, and it
means a server change reaches users without republishing.

`agents/mcp-plugin` **pins** them on purpose, for these reasons:

- **Change control.** A new or changed tool means a new package version, which goes back through the
  admin catalog. For an agent other people's data flows through, that review step is a feature.
- **Reproducibility.** The package fully describes what the agent can call, so the validator can check
  every declared function against a real tool.
- **No drift.** `scripts/sync_mcp_tools.py` generates `mcp-tools.json` from the server's own `tools/list`.
  CI fails if the committed copy differs, so pinning doesn't mean stale definitions.

Choose dynamic when the server is yours, changes often, and you trust its deployment pipeline more
than a package review.

## MCP: two different "plugin" routes

Microsoft uses "plugin" for two different things [11]:

1. **MCP plugin as a declarative agent action.** This uses the plugin manifest with a `RemoteMCPServer`
   runtime, and the tools are available only through that agent. That's what this repo builds.
2. **Microsoft 365 plugin package.** This route registers a remote MCP server in the app manifest's
   `agentConnectors` array (app manifest 1.29+) for the experiences that support it. It's a separate
   route with separate tooling.

## Sources

1. [Agent Builder in Microsoft 365 Copilot](https://learn.microsoft.com/microsoft-365/copilot/extensibility/agent-builder), updated 2026-11-16
2. [Choose between Microsoft 365 Copilot and Copilot Studio to build your agent](https://learn.microsoft.com/microsoft-365-copilot/extensibility/copilot-studio-experience), updated 2026-11-16
3. [Choose the right tool to build your declarative agent](https://learn.microsoft.com/microsoft-365/copilot/extensibility/declarative-agent-tool-comparison), updated 2026-11-12
4. [Declarative agent manifest schema 1.9](https://learn.microsoft.com/microsoft-365/copilot/extensibility/declarative-agent-manifest-1.9) and [schema.json](https://developer.microsoft.com/json-schemas/copilot/declarative-agent/v1.9/schema.json)
5. [What's new in Microsoft 365 Copilot extensibility](https://learn.microsoft.com/microsoft-365/copilot/extensibility/whats-new), updated 2026-11-13
6. [Connect your agent to an existing MCP server (Copilot Studio)](https://learn.microsoft.com/microsoft-copilot-studio/mcp-add-existing-server-to-agent), updated 2026-11-18
7. [API and MCP plugin manifest schema 2.4](https://learn.microsoft.com/microsoft-365-copilot/extensibility/plugin-manifest-2.4) and [schema.json](https://developer.microsoft.com/json-schemas/copilot/plugin/v2.4/schema.json)
8. [Dynamic tool discovery for MCP plugins](https://learn.microsoft.com/microsoft-365/copilot/extensibility/plugin-dynamic-tool-discovery)
9. [Build plugins from an MCP server](https://learn.microsoft.com/microsoft-365/copilot/extensibility/build-mcp-plugins), updated 2026-11-16
10. [Plugins for Microsoft 365 Copilot](https://learn.microsoft.com/copilot-plugins/roadmap)
11. [Configure remote MCP servers for Microsoft 365 Copilot plugins](https://learn.microsoft.com/plugins/configure-plugin-mcp-servers)
