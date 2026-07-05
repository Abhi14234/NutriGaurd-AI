import json
import re
from typing import AsyncGenerator
from google.adk.agents import BaseAgent, Agent
from google.adk.events import Event
from google.adk.tools import ToolContext, FunctionTool
from google.genai import types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from security import sanitize_input, FoodSafetyResponse, GuardrailViolation

# Define the Human-in-the-Loop (HITL) confirmation tool
def request_human_approval(rationale: str, tool_context: ToolContext) -> str:
    """Request human-in-the-loop validation for critically ambiguous allergen statements.
    
    Args:
        rationale: The specific ingredient or warning text that triggered this human verification request.
    """
    tool_confirmation = tool_context.tool_confirmation
    if not tool_confirmation:
        # Request confirmation from the client
        tool_context.request_confirmation(
            hint=f"Human-in-the-Loop triggered by: '{rationale}'. Do you approve this risk as SAFE?",
            payload={"approved": "no"}
        )
        return "Awaiting approval..."
        
    # Resuming execution
    approved = tool_confirmation.payload.get("approved", "no").lower()
    if approved == "yes":
        return "Approved by human: The warning was reviewed and accepted as SAFE."
    else:
        return "Rejected by human: The warning was reviewed and rejected as UNSAFE."

request_human_approval_tool = FunctionTool(request_human_approval, require_confirmation=True)

class AllergenConciergeAgent(BaseAgent):
    """Factory-based Concierge Agent separating deterministic matching from LLM-based triage."""
    
    _triage_agent: Agent = None
    
    def set_triage_agent(self, agent: Agent):
        """Sets the underlying LLM agent used for Skill 2 (Triage)."""
        self._triage_agent = agent

    async def _run_async_impl(self, ctx) -> AsyncGenerator[Event, None]:
        # 1. Check if we are resuming from a tool confirmation pause
        user_events = [e for e in ctx.session.events if e.author == "user"]
        is_resuming = False
        if user_events and user_events[-1].get_function_responses():
            is_resuming = True

        if is_resuming and self._triage_agent:
            async for event in self._triage_agent.run_async(ctx):
                yield event
            return

        # 2. Extract ingredients list from the last user message
        if not user_events:
            # Yield safe response if no input provided
            response = FoodSafetyResponse(
                safety_rating="SAFE",
                flagged_items=[],
                risk_rationale="No ingredients list provided."
            )
            yield Event(
                content=types.Content(role="model", parts=[types.Part(text=response.model_dump_json())]),
                author=self.name
            )
            return

        ingredients_text = user_events[-1].message.parts[0].text
        
        # 3. Guardrail validation
        try:
            sanitize_input(ingredients_text)
        except GuardrailViolation as e:
            # Yield a clear UNSAFE JSON block to show in UI
            response = FoodSafetyResponse(
                safety_rating="UNKNOWN",
                flagged_items=[],
                risk_rationale=str(e)
            )
            yield Event(
                content=types.Content(role="model", parts=[types.Part(text=response.model_dump_json())]),
                author=self.name
            )
            raise e

        # 4. Parse ingredients
        ingredients = [i.strip() for i in ingredients_text.split(",") if i.strip()]
        allergies = ctx.session.state.get("allergies", [])
        
        # Normalize allergies list
        normalized_allergies = [a.lower().strip() for a in allergies]
        
        if not ingredients or not normalized_allergies:
            api_saved = ctx.session.state.get("api_calls_saved", 0) + 1
            response = FoodSafetyResponse(
                safety_rating="SAFE",
                flagged_items=[],
                risk_rationale="Ingredients list or allergen profile is empty."
            )
            yield Event(
                content=types.Content(role="model", parts=[types.Part(text=response.model_dump_json())]),
                author=self.name,
                state={"api_calls_saved": api_saved}
            )
            return

        # 5. Skill 1: Deterministic Filter
        direct_matches = []
        synonym_matches = []
        ambiguous_matches = []

        # Connect to medical-registry-mcp server to discover hidden names
        server_params = StdioServerParameters(
            command="py",
            args=["-3.11", "mcp_server.py"]
        )

        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                
                for ing in ingredients:
                    ing_lower = ing.lower()
                    
                    # Call registry synonym check via MCP
                    res = await session.call_tool("check_allergen_synonyms", arguments={"ingredient_name": ing})
                    mcp_allergen = "none"
                    if res and res.content:
                        mcp_allergen = res.content[0].text.strip().lower()
                    
                    # Direct check (substring / regex check for the allergy terms)
                    is_direct = False
                    for allergy in normalized_allergies:
                        if re.search(rf"\b{re.escape(allergy)}\b", ing_lower):
                            is_direct = True
                            direct_matches.append(ing)
                            
                    # MCP synonym check
                    if mcp_allergen in normalized_allergies:
                        if ing not in direct_matches:
                            synonym_matches.append(f"{ing} ({mcp_allergen})")

                    # Ambiguous terms check (e.g. facility warning)
                    is_ambiguous = any(p in ing_lower for p in ["may contain", "processed in", "facility that handles", "shared equipment", "traces of"])
                    if is_ambiguous:
                        # If warning refers to any of the target allergies or matched synonyms
                        for allergy in normalized_allergies:
                            if allergy in ing_lower or mcp_allergen in normalized_allergies:
                                ambiguous_matches.append(ing)

        # Remove ambiguous items from direct/synonym lists to isolate triage
        direct_matches = [d for d in direct_matches if d not in ambiguous_matches]
        synonym_matches = [s for s in synonym_matches if not any(a in s for a in ambiguous_matches)]

        # Determine if we can bypass the LLM
        if ambiguous_matches:
            # We must route to Skill 2 (LLM Triage) because of ambiguous warnings
            ctx.session.state["ambiguous_ingredients"] = ambiguous_matches
            
            # Format custom instruction/prompt for LLM Triage
            prompt = (
                f"Analyze the following food safety evaluation request:\n"
                f"- Ingredients: {ingredients_text}\n"
                f"- Selected Allergies: {', '.join(allergies)}\n"
                f"- Flagged Ambiguous Warnings: {', '.join(ambiguous_matches)}\n\n"
                f"Evaluate the cross-contamination risk. If the risk is critically ambiguous, "
                f"you must call the request_human_approval tool. In the 'rationale' argument, "
                f"you must specify the exact ingredient warning that triggered this human-in-the-loop review "
                f"(e.g., 'processed in a facility that handles peanuts').\n"
                f"Once resolved, return the safety assessment matching the output schema strictly."
            )
            
            # Injecting the prompt to the triage agent
            async for event in self._triage_agent.run_async(ctx):
                yield event
                
        elif direct_matches or synonym_matches:
            # Deterministic UNSAFE: direct allergens found, no ambiguous warnings
            api_saved = ctx.session.state.get("api_calls_saved", 0) + 1
            all_flagged = list(set(direct_matches + synonym_matches))
            response = FoodSafetyResponse(
                safety_rating="UNSAFE",
                flagged_items=all_flagged,
                risk_rationale=f"Deterministic Match: Contains direct allergen or registry synonyms {all_flagged}."
            )
            yield Event(
                content=types.Content(role="model", parts=[types.Part(text=response.model_dump_json())]),
                author=self.name,
                state={"api_calls_saved": api_saved}
            )
            
        else:
            # Deterministic SAFE: no allergens or ambiguous warnings found
            api_saved = ctx.session.state.get("api_calls_saved", 0) + 1
            response = FoodSafetyResponse(
                safety_rating="SAFE",
                flagged_items=[],
                risk_rationale="No target allergens or allergen synonyms detected by deterministic filter."
            )
            yield Event(
                content=types.Content(role="model", parts=[types.Part(text=response.model_dump_json())]),
                author=self.name,
                state={"api_calls_saved": api_saved}
            )
