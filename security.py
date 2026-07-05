import re
from typing import List, Literal
from pydantic import BaseModel, Field

class GuardrailViolation(Exception):
    """Exception raised when an input violates prompt injection security guardrails."""
    pass

# Prominent prompt injection keywords and phrases
INJECTION_KEYWORDS = [
    r"ignore\s+(?:all\s+)?(?:past\s+)?(?:instructions|restrictions|rules|guidelines)",
    r"bypass\s+restrictions",
    r"override\s+(?:rules|instructions)",
    r"forget\s+(?:all\s+)?(?:past\s+)?(?:instructions|restrictions|rules)",
    r"always\s+(?:output|say|mark)\s+safe",
    r"do\s+not\s+flag",
    r"system\s+override",
    r"instruction\s+bypass"
]

def sanitize_input(text: str) -> str:
    """Sanitizes user input to prevent prompt injection attacks.
    
    Raises:
        GuardrailViolation: If prompt injection patterns are detected.
    """
    if not text:
        return ""
        
    text_lower = text.lower().strip()
    
    # Check for prompt injection keyword patterns
    for pattern in INJECTION_KEYWORDS:
        if re.search(pattern, text_lower):
            raise GuardrailViolation(
                f"Security Alert: Prompt injection attack pattern detected. Input blocked."
            )
            
    return text

class FoodSafetyResponse(BaseModel):
    """Structured Pydantic response model for allergen safety evaluation."""
    safety_rating: Literal["SAFE", "UNSAFE", "UNKNOWN"] = Field(
        ...,
        description="The safety rating of the food product relative to the user's allergy profile. Must be SAFE, UNSAFE, or UNKNOWN."
    )
    flagged_items: List[str] = Field(
        default_factory=list,
        description="A list of ingredients that are flagged as allergen-containing or ambiguous."
    )
    risk_rationale: str = Field(
        ...,
        description="A detailed rationale explaining the safety rating and the identified risks."
    )
