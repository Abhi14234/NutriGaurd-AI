from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.agents import Agent
from google.adk.models.google_llm import Gemini
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset, StdioServerParameters, StdioConnectionParams

from agent import AllergenConciergeAgent, request_human_approval_tool
from security import FoodSafetyResponse

def create_allergen_concierge() -> AllergenConciergeAgent:
    """Assembles the Allergen Concierge Agent with its components."""
    # 1. Setup the MCP Toolset to connect to the medical-registry-mcp server
    mcp_toolset = McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command="py",
                args=["-3.11", "mcp_server.py"]
            ),
            timeout=30
        )
    )
    
    # 2. Setup the native Gemini model
    gemini_model = Gemini(model="gemini-2.5-flash")
    
    # 3. Define the LLM-based Triage Agent (Skill 2)
    triage_agent = Agent(
        name="medical_triage_agent",
        model=gemini_model,
        instruction=(
            "You are the medical cross-contamination triage agent. Your job is to analyze ambiguous warnings "
            "(e.g., 'may contain', 'processed in a facility that handles') and evaluate the safety of the ingredient list "
            "against the user's allergy profile.\n"
            "If the warning is critically ambiguous and safety is uncertain, you MUST invoke request_human_approval to ask "
            "the user for confirmation. If approved, mark SAFE. If rejected, mark UNSAFE.\n"
            "You must output strictly according to the response schema: FoodSafetyResponse."
        ),
        output_schema=FoodSafetyResponse,
        tools=[mcp_toolset, request_human_approval_tool]
    )
    
    # 4. Instantiate the custom Orchestrator Agent
    concierge_agent = AllergenConciergeAgent(
        name="allergen_concierge_agent",
        output_schema=FoodSafetyResponse
    )
    concierge_agent.set_triage_agent(triage_agent)
    
    return concierge_agent

def create_runner(session_service=None) -> Runner:
    """Creates a Runner instance for execution."""
    if session_service is None:
        session_service = InMemorySessionService()
        
    agent = create_allergen_concierge()
    
    return Runner(
        app_name="NutriGuard",
        agent=agent,
        session_service=session_service
    )
