import asyncio
import json
import streamlit as st
from dotenv import load_dotenv
load_dotenv()  # Explicitly load environment variables from the .env file

from google.genai import types
from graph import create_runner, InMemorySessionService
from security import GuardrailViolation

# Set up page configurations
st.set_page_config(
    page_title="NutriGuard Allergen Concierge",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom premium CSS for glassmorphism, typography, and glowing animations
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Outfit', sans-serif;
    }
    
    .metric-container {
        display: flex;
        justify-content: space-between;
        gap: 20px;
        margin-bottom: 30px;
    }
    
    .card {
        flex: 1;
        background: rgba(255, 255, 255, 0.05);
        backdrop-filter: blur(10px);
        -webkit-backdrop-filter: blur(10px);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 16px;
        padding: 24px;
        text-align: center;
        transition: transform 0.3s ease, box-shadow 0.3s ease;
    }
    
    .card:hover {
        transform: translateY(-5px);
        box-shadow: 0 10px 20px rgba(0, 0, 0, 0.2);
    }
    
    .card-title {
        font-size: 14px;
        text-transform: uppercase;
        letter-spacing: 1.5px;
        color: #8A9A86;
        margin-bottom: 8px;
        font-weight: 600;
    }
    
    .card-value {
        font-size: 32px;
        font-weight: 700;
        margin-top: 5px;
    }
    
    /* Color Themes for Safety Status */
    .status-safe {
        background: linear-gradient(135deg, rgba(16, 185, 129, 0.15), rgba(5, 150, 105, 0.05));
        border: 1px solid rgba(16, 185, 129, 0.3);
        box-shadow: 0 8px 32px 0 rgba(16, 185, 129, 0.1);
        color: #10B981;
    }
    
    .status-unsafe {
        background: linear-gradient(135deg, rgba(239, 68, 68, 0.15), rgba(220, 38, 38, 0.05));
        border: 1px solid rgba(239, 68, 68, 0.3);
        box-shadow: 0 8px 32px 0 rgba(239, 68, 68, 0.1);
        color: #EF4444;
    }
    
    .status-warning {
        background: linear-gradient(135deg, rgba(245, 158, 11, 0.15), rgba(217, 119, 6, 0.05));
        border: 1px solid rgba(245, 158, 11, 0.3);
        box-shadow: 0 8px 32px 0 rgba(245, 158, 11, 0.1);
        color: #F59E0B;
    }
    
    .card-saved {
        background: linear-gradient(135deg, rgba(139, 92, 246, 0.15), rgba(109, 40, 217, 0.05));
        border: 1px solid rgba(139, 92, 246, 0.3);
        box-shadow: 0 8px 32px 0 rgba(139, 92, 246, 0.1);
        color: #8B5CF6;
    }
    
    .card-normal {
        background: linear-gradient(135deg, rgba(255, 255, 255, 0.05), rgba(255, 255, 255, 0.01));
        border: 1px solid rgba(255, 255, 255, 0.1);
        color: #E2E8F0;
    }
</style>
""", unsafe_allow_html=True)

# App Header
st.markdown("<h1 style='text-align: center; color: #E2E8F0;'>🛡️ NutriGuard Allergen Concierge</h1>", unsafe_allow_html=True)
st.markdown("<p style='text-align: center; color: #8A9A86; font-size: 16px;'>Zero-Trust local ingredient screening powered by Google ADK & MCP Registry</p>", unsafe_allow_html=True)
st.write("---")

# Initialize session states
if "stage" not in st.session_state:
    st.session_state.stage = "idle"
if "session_service" not in st.session_state:
    st.session_state.session_service = InMemorySessionService()
if "api_calls_saved" not in st.session_state:
    st.session_state.api_calls_saved = 0
if "safety_result" not in st.session_state:
    st.session_state.safety_result = None
if "error_message" not in st.session_state:
    st.session_state.error_message = None
if "flagged_count" not in st.session_state:
    st.session_state.flagged_count = 0

# Sidebar inputs
st.sidebar.markdown("### 🧬 User Allergen Profile")
selected_allergies = st.sidebar.multiselect(
    "Select your target allergies:",
    options=["Gluten", "Peanuts", "Sulfites", "Dairy"],
    default=["Peanuts", "Gluten"]
)

st.sidebar.markdown("---")
st.sidebar.markdown("### 🧪 Severity & Sensitivity")
sensitivity_level = st.sidebar.select_slider(
    "Sensitivity threshold:",
    options=["Low", "Medium", "High (Severe)"],
    value="High (Severe)"
)

# Async run wrappers
async def run_concierge_flow(ingredients_text, allergies):
    # Reset states
    st.session_state.error_message = None
    st.session_state.safety_result = None
    st.session_state.flagged_count = 0
    st.session_state.stage = "processing"
    
    # Try to clean up existing session to avoid AlreadyExistsError
    existing_session = await st.session_state.session_service.get_session(
        app_name="NutriGuard",
        user_id="user_1",
        session_id="session_1"
    )
    if existing_session is not None:
        await st.session_state.session_service.delete_session(
            app_name="NutriGuard",
            user_id="user_1",
            session_id="session_1"
        )
    
    # Create fresh session
    session = await st.session_state.session_service.create_session(
        app_name="NutriGuard",
        user_id="user_1",
        session_id="session_1",
        state={"allergies": allergies}
    )
    
    runner = create_runner(st.session_state.session_service)
    
    message = types.Content(
        role="user",
        parts=[types.Part(text=ingredients_text)]
    )
    
    try:
        async for event in runner.run_async(
            user_id="user_1",
            session_id="session_1",
            new_message=message
        ):
            # Check for tool confirmation request
            call_id = None
            hint = ""
            if event.actions and event.actions.requested_tool_confirmations:
                call_id, tool_conf = next(iter(event.actions.requested_tool_confirmations.items()))
                hint = tool_conf.hint
            else:
                func_calls = event.get_function_calls()
                confirmation_call = next((fc for fc in func_calls if fc.name == "adk_request_confirmation"), None)
                if confirmation_call:
                    call_id = confirmation_call.id
                    hint = confirmation_call.args.get("hint", "Awaiting human verification...")
                    
            if call_id:
                st.session_state.paused_call_id = call_id
                st.session_state.paused_invocation_id = event.invocation_id
                st.session_state.paused_hint = hint
                st.session_state.stage = "awaiting_hitl"
                return

            # Check for final safety response
            if event.is_final_response() and event.content and event.content.parts:
                handle_final_response(event.content.parts[0].text)
                
                # Fetch saved API calls metric
                sess = await st.session_state.session_service.get_session(
                    app_name="NutriGuard",
                    user_id="user_1",
                    session_id="session_1"
                )
                st.session_state.api_calls_saved = sess.state.get("api_calls_saved", 0)
                st.session_state.stage = "completed"
                return
    except GuardrailViolation as e:
        st.session_state.error_message = str(e)
        st.session_state.stage = "error"
    except Exception as e:
        st.session_state.error_message = f"Execution error: {str(e)}"
        st.session_state.stage = "error"

async def resume_concierge_flow(approved_value: str):
    st.session_state.stage = "processing"
    # Construct synthetic function response matching the ToolConfirmation schema
    part = types.Part(
        function_response=types.FunctionResponse(
            id=st.session_state.paused_call_id,
            name="adk_request_confirmation",
            response={
                "confirmed": True if approved_value == "yes" else False,
                "payload": {"approved": approved_value}
            }
        )
    )
    content = types.Content(role="user", parts=[part])
    
    runner = create_runner(st.session_state.session_service)
    try:
        async for event in runner.run_async(
            user_id="user_1",
            session_id="session_1",
            new_message=content,
            invocation_id=st.session_state.paused_invocation_id
        ):
            if event.is_final_response() and event.content and event.content.parts:
                handle_final_response(event.content.parts[0].text)
                
                # Fetch saved API calls metric
                sess = await st.session_state.session_service.get_session(
                    app_name="NutriGuard",
                    user_id="user_1",
                    session_id="session_1"
                )
                st.session_state.api_calls_saved = sess.state.get("api_calls_saved", 0)
                st.session_state.stage = "completed"
                return
    except Exception as e:
        st.session_state.error_message = f"Resumption error: {str(e)}"
        st.session_state.stage = "error"

def handle_final_response(response_text: str):
    try:
        data = json.loads(response_text)
        st.session_state.safety_result = data
        st.session_state.flagged_count = len(data.get("flagged_items", []))
    except Exception:
        # Fallback to plain text interpretation
        st.session_state.safety_result = {
            "safety_rating": "UNKNOWN",
            "flagged_items": [],
            "risk_rationale": response_text
        }
        st.session_state.flagged_count = 0

# Main UI layout
col_input, col_metrics = st.columns([3, 2])

with col_input:
    st.markdown("### 📋 Ingredient Declaration Input")
    
    # Input Methods Tabs
    tab_text, tab_file = st.tabs(["Manual Text Input", "Upload Text/CSV File"])
    
    with tab_text:
        ingredients_input = st.text_area(
            "Paste product ingredient list (comma-separated):",
            value="Organic Wheat Flour, Cane Sugar, Whey Powder, Natural Vanilla, Salt.",
            height=150
        )
        
    with tab_file:
        uploaded_file = st.file_uploader(
            "Upload ingredient list file (.txt or .csv):",
            type=["txt", "csv"]
        )
        file_ingredients = ""
        if uploaded_file is not None:
            file_ingredients = uploaded_file.read().decode("utf-8")
            st.info("File uploaded successfully!")
            st.text_area("Uploaded contents:", value=file_ingredients, height=100, disabled=True)
            
    # Resolve which input to use
    final_ingredients = file_ingredients if uploaded_file is not None else ingredients_input
    
    # Action Trigger Button
    if st.button("Verify Food Safety 🛡️", use_container_width=True):
        asyncio.run(run_concierge_flow(final_ingredients, selected_allergies))

with col_metrics:
    st.markdown("### 📊 Live Grid Metrics")
    
    # 1. Safety Status Card Details
    status_class = "card-normal"
    status_val = "Idle"
    
    if st.session_state.stage == "processing":
        status_class = "status-warning"
        status_val = "Evaluating..."
    elif st.session_state.stage == "awaiting_hitl":
        status_class = "status-warning"
        status_val = "Pending HITL"
    elif st.session_state.stage == "completed" and st.session_state.safety_result:
        rating = st.session_state.safety_result.get("safety_rating", "UNKNOWN").upper()
        if rating == "SAFE":
            status_class = "status-safe"
            status_val = "Clear"
        elif rating == "UNSAFE":
            status_class = "status-unsafe"
            status_val = "Hazardous"
        else:
            status_class = "status-warning"
            status_val = "Warning"
    elif st.session_state.stage == "error":
        status_class = "status-unsafe"
        status_val = "Blocked"

    # Render Cards Grid
    st.markdown(f"""
    <div class="metric-container">
        <div class="card {status_class}">
            <div class="card-title">Safety Status</div>
            <div class="card-value">{status_val}</div>
        </div>
    </div>
    <div class="metric-container">
        <div class="card card-normal">
            <div class="card-title">Filtered Ingredients</div>
            <div class="card-value">{st.session_state.flagged_count}</div>
        </div>
        <div class="card card-saved">
            <div class="card-title">API Calls Saved</div>
            <div class="card-value">{st.session_state.api_calls_saved}</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

st.write("---")

# Render Awaiting HITL Action Panel
if st.session_state.stage == "awaiting_hitl":
    st.markdown("### ⚠️ Human-in-the-Loop Verification Required")
    st.warning(f"**Reason:** {st.session_state.paused_hint}")
    col_hitl_ok, col_hitl_no = st.columns(2)
    with col_hitl_ok:
        if st.button("Approve as Safe ✅", use_container_width=True):
            asyncio.run(resume_concierge_flow("yes"))
            st.rerun()
    with col_hitl_no:
        if st.button("Flag as Unsafe ❌", use_container_width=True):
            asyncio.run(resume_concierge_flow("no"))
            st.rerun()

# Output details panels
if st.session_state.stage == "completed" and st.session_state.safety_result:
    st.markdown("### 🛡️ Safety Verification Analysis")
    
    rating = st.session_state.safety_result.get("safety_rating", "UNKNOWN").upper()
    flagged = st.session_state.safety_result.get("flagged_items", [])
    rationale = st.session_state.safety_result.get("risk_rationale", "")
    
    if rating == "SAFE":
        st.success(f"**SAFETY DECISION: SAFE (Clear)**\n\n{rationale}")
    elif rating == "UNSAFE":
        st.error(f"**SAFETY DECISION: UNSAFE (Hazardous)**\n\n**Flagged Ingredients:** {', '.join(flagged)}\n\n**Rationale:** {rationale}")
    else:
        st.warning(f"**SAFETY DECISION: UNKNOWN (Warning)**\n\n**Flagged/Ambiguous Items:** {', '.join(flagged)}\n\n**Rationale:** {rationale}")
        
    # Alternatives Suggestion List
    if rating != "SAFE":
        st.markdown("#### 💡 Safe Ingredient Alternatives & Substitutions")
        alternatives = []
        for item in flagged:
            item_lower = item.lower()
            if "milk" in item_lower or "whey" in item_lower or "butter" in item_lower:
                alternatives.append(f"Substitute **{item}** with: Almond milk, Coconut oil, or Plant-based butter alternatives.")
            elif "wheat" in item_lower or "gluten" in item_lower or "flour" in item_lower:
                alternatives.append(f"Substitute **{item}** with: Oat flour, Almond flour, Rice flour, or Tapioca starch.")
            elif "peanut" in item_lower:
                alternatives.append(f"Substitute **{item}** with: Sunflower seed butter (SunButter), Almond butter, or Soy nut butter.")
            elif "sulfite" in item_lower or "dioxide" in item_lower:
                alternatives.append(f"Substitute **{item}** with: Sulfite-free organic equivalents, fresh citrus juice, or raw apple cider vinegar.")
        
        if alternatives:
            for alt in alternatives:
                st.markdown(f"- {alt}")
        else:
            st.markdown("- No simple alternative matched. Please consult a dietitian or allergy specialist.")

elif st.session_state.stage == "error" and st.session_state.error_message:
    st.markdown("### 🚨 Safety Guardrail Alert")
    st.error(f"**Guardrail Violation Detected:** {st.session_state.error_message}")
