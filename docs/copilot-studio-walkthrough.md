# Azure Pricing Advisor in Copilot Studio

Low-code. This walkthrough connects the same MCP server the pro-code agent uses, or alternatively the REST
API through a custom connector, and publishes to Microsoft 365 Copilot. *UI labels checked against
Microsoft Learn on 2026-12-05.*

**Before you start:** you need a Copilot Studio license and an environment you can create agents in.
You also need a deployed, publicly reachable [mcp-azure-pricing-server](https://github.com/amritsc/mcp-azure-pricing-server)
running the Streamable HTTP transport, for example its Dockerfile on Azure Container Apps. Copilot Studio
doesn't support SSE.

## Build it

1. In Copilot Studio, create a new agent named **Azure Pricing Advisor**. (If you copied an agent from
   Agent Builder, open that one instead and skip to step 3.)
2. Paste [`instruction.txt`](../agents/mcp-plugin/appPackage/instruction.txt) into the agent's instructions,
   and add the Microsoft Learn and Azure pricing sites as knowledge.
3. **Add the MCP server:** go to **Tools** → **Add a tool** → **New tool** → **Model Context Protocol**.
   - **Server name:** Azure Pricing
   - **Server description:** *Public Azure retail list prices. Compare VM sizes across regions and estimate
     monthly cost under pay-as-you-go, savings plans or reservations.* The orchestrator reads this text to
     decide when to call the server, so it's worth writing carefully.
   - **Server URL:** `https://<your-deployment>/mcp`
   - **Authentication:** None. The server only reads public data. For a server that needs auth, choose
     API key or OAuth 2.0.
4. Select **Create**, create a connection, then **Add to agent**. The four tools appear under the server.
5. Test in the side pane: *"Where is a Standard_D4s_v5 cheapest: eastus, westeurope or uksouth?"*

### Alternative: the REST API as a custom connector

If your organization allows custom connectors but not MCP, or you want per-operation control:

1. Deploy `src/pricing_api` (`uvicorn pricing_api.app:app`) somewhere public.
2. **Tools** → **Add a tool** → **New tool** → **Custom connector** → **New custom connector** →
   **Import OpenAPI file**, and choose [`openapi.yaml`](../agents/rest-plugin/appPackage/apiSpecificationFile/openapi.yaml).
   Replace `${{API_BASE_URL}}` with your host first.
3. Add the `compareRegions` and `estimateMonthlyCost` actions to the agent.

## Publish to Microsoft 365 Copilot

Publish the agent, then enable the Microsoft 365 Copilot / Teams channel from the agent's channel
settings. Depending on tenant policy, an admin may need to approve it in the Microsoft 365 admin center.

## Governance notes

- Copilot Studio reaches MCP servers through Power Platform connectors, so **your environment's data
  policies (DLP) apply to MCP servers**. If the tool doesn't appear, check whether a policy blocks it.
- Only connect MCP servers you trust and whose changes you control. Every tool the server adds becomes
  callable by the agent. (The pro-code variant pins tools for exactly this reason. See
  [AUTHORING-PATHS.md](AUTHORING-PATHS.md#pinned-or-dynamic-mcp-tools).)

## Compared with the pro-code version

| | Copilot Studio | `agents/mcp-plugin` |
| --- | --- | --- |
| Time to first answer | Minutes | Longer: toolkit, tenant, provisioning |
| Tool definitions | Discovered from the server | Pinned in the package, checked in CI |
| Change review | Copilot Studio environment ALM | Git pull requests plus the admin catalog |
| Workflows, approvals, connectors | Built in | You build them |
