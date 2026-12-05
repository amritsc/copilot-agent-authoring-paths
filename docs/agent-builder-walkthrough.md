# Azure Pricing Advisor in Agent Builder

No code. This builds the same agent as the pro-code packages and shows exactly where Agent Builder
stops. *UI labels checked against Microsoft Learn on 2026-12-05. Microsoft renames these often, so
if a label has moved, look for the nearest equivalent.*

## Build it

1. In Microsoft 365 Copilot (microsoft365.com/chat, or the Copilot app in Teams), select **Create agent**.
2. On the **Describe** tab, paste this description, or skip to **Configure** and fill the fields in yourself:

   > An agent that explains Azure pricing models (pay-as-you-go, savings plans, reservations, Spot)
   > and helps people reason about VM costs, citing Microsoft Learn.

3. On **Configure**:
   - **Name:** Azure Pricing Advisor
   - **Instructions:** paste [`agents/mcp-plugin/appPackage/instruction.txt`](../agents/mcp-plugin/appPackage/instruction.txt),
     then delete the lines that name tools (`list_skus`, `compare_regions`, `estimate_monthly_cost`,
     `search_prices`). Agent Builder has nothing for them to call.
   - **Knowledge:** turn on **Web content** and add these sites:
     `https://learn.microsoft.com/azure/cost-management-billing` and `https://azure.microsoft.com/pricing`.
     Optionally add a SharePoint folder with your organization's own pricing guidance.
   - **Conversation starters:** "How does a savings plan differ from a reservation?" and "When does Spot make sense?"
4. Try it in the test pane, then select **Create**. Share it with people, groups or a team.

## Where it stops

Ask it *"What does a Standard_D4s_v5 cost per hour in East US?"*

It can explain how VM pricing works and point you to the pricing page. It can't return a
reliable current number, because it has no way to call the Retail Prices API, and web content
grounding isn't a price lookup. Agent Builder doesn't support authoring actions that call
external services.

That's the boundary this repo exists to show. To cross it:

- **Low-code:** use **Copy to Copilot Studio** from the agent's menu, then follow
  [copilot-studio-walkthrough.md](copilot-studio-walkthrough.md) from step 3.
- **Pro-code:** use [`agents/mcp-plugin`](../agents/mcp-plugin) or [`agents/rest-plugin`](../agents/rest-plugin).

## What carried over and what didn't

| | Agent Builder version | Pro-code version |
| --- | --- | --- |
| Instructions | Same text, minus tool references | Full text |
| Web grounding on Learn and pricing pages | Yes | Yes (`WebSearch` capability with `sites`) |
| Live prices, region comparison, monthly estimates | **No** | Yes |
| Lives in source control and passes CI | No | Yes |
