# 🛡️ NutriGuard Allergen Concierge

NutriGuard Allergen Concierge is a quota-efficient, zero-trust food safety concierge application built with **Google ADK 2.0** and **Streamlit**. It screens ingredient declarations against a user's allergy profile (e.g., Gluten, Dairy, Peanuts, Sulfites) using a hybrid local/LLM-triage approach.

## 📊 System Architecture & Workflow

The architecture follows a zero-trust model where ingredient declarations are processed locally using deterministic rules and an **MCP (Model Context Protocol)** server synonym registry. LLM calls are strictly gated and are only deployed for ambiguous edge cases (e.g., cross-contamination warnings like *"processed in a facility that handles..."*).

```mermaid
graph TD
    A[User Inputs Ingredients & Allergies] --> B[Input Guardrails: Check for Prompt Injection]
    B -- Injection Detected --> C[Block & Raise GuardrailViolation]
    B -- Input Safe --> D[Skill 1: Local Deterministic Filter]
    
    D --> E{Direct Allergen or MCP Synonym Match?}
    E -- Yes --> F[Direct Match Blocked: Output Structured UNSAFE]
    E -- No --> G{Contains Ambiguous Warnings?}
    
    G -- No --> H[Direct Clearance: Output Structured SAFE]
    G -- Yes --> I[Skill 2: Route to LLM Triage Agent]
    
    I --> J{Risk Critically Ambiguous?}
    J -- No --> K[Output Structured Assessment]
    J -- Yes --> L[Trigger request_human_approval Tool]
    
    L --> M[Pause Workflow & Request Human confirmation]
    M --> N{User Choice in UI}
    N -- Approve as Safe --> O[Resume workflow with confirmed=True]
    N -- Flag as Unsafe --> P[Resume workflow with confirmed=False]
    
    O --> Q[Output Structured SAFE Assessment]
    P --> R[Output Structured UNSAFE Assessment]

    style F fill:#f9d5d5,stroke:#dc3545,stroke-width:2px;
    style H fill:#d5f9d5,stroke:#28a745,stroke-width:2px;
    style C fill:#f9d5d5,stroke:#dc3545,stroke-width:2px;
    style Q fill:#d5f9d5,stroke:#28a745,stroke-width:2px;
    style R fill:#f9d5d5,stroke:#dc3545,stroke-width:2px;
```

---

## 📁 File Structure

- 🛡️ **`security.py`**: Handles input guardrails (sanitizes ingredients to block prompt injection attacks) and declares the Pydantic output schema `FoodSafetyResponse` (`safety_rating`, `flagged_items`, `risk_rationale`).
- 🧬 **`mcp_server.py`**: FastMCP registry server exposing `check_allergen_synonyms` to translate hidden ingredients (e.g., Whey $\rightarrow$ Dairy, Semolina $\rightarrow$ Gluten) using standard local lookup maps.
- 🤖 **`agent.py`**: Contains `AllergenConciergeAgent` subclassing `BaseAgent`. Implements the two key skills: Deterministic screening (calling MCP local tools) and LLM-based Triage (with human confirmation loops).
- 🔗 **`graph.py`**: Connects the stdio MCP server params, configures the Gemini LLM Model, ties the `request_human_approval` confirmation tool, and exports the ADK runner.
- 🖥️ **`app.py`**: High-fidelity Streamlit frontend providing the multiselect allergen profile selection, file/text input methods, a live safety grid metrics card panel, and an interactive confirmation prompt.
- 🧪 **`eval_suite.py`**: Comprehensive test suite verifying benign lists, hazardous recipes, adversarial prompt injections, and end-to-end Human-in-the-Loop flow completion.
- 📝 **`requirements.txt`**: Declares package versions (`google-adk`, `streamlit`, `mcp`, `pydantic`, `pytest`, `pytest-asyncio`, `python-dotenv`).

---

## 🚀 Setup & Run Instructions

### 1. Prerequisites
Ensure you have **Python 3.11** installed.

### 2. Install Dependencies
Clone the repository and install all dependencies using:
```bash
pip install -r requirements.txt
```

### 3. Configure API Key
Create a `.env` file in the root directory (or open the existing one) and populate your Gemini API Key:
```env
GEMINI_API_KEY=your_actual_gemini_api_key
```

### 4. Run Automated Evaluation Tests
Verify that all components and safety logic pass before deploying:
```bash
pytest eval_suite.py -v
```

### 5. Launch the Dashboard
Run the Streamlit frontend web server:
```bash
streamlit run app.py
```
Open [http://localhost:8501](http://localhost:8501) in your browser to interact with the concierge.
