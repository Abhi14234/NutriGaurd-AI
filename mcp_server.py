import sys
from mcp.server.fastmcp import FastMCP

# Initialize FastMCP server named medical-registry-mcp
mcp = FastMCP("medical-registry-mcp")

# Database mapping allergen synonyms to standard allergen categories
# Standard categories: "Gluten", "Peanuts", "Sulfites", "Dairy"
SYNONYM_REGISTRY = {
    # Dairy synonyms
    "whey": "dairy",
    "casein": "dairy",
    "lactose": "dairy",
    "butter": "dairy",
    "cream": "dairy",
    "milk": "dairy",
    "ghee": "dairy",
    "yogurt": "dairy",
    "cheese": "dairy",
    "curd": "dairy",
    
    # Peanut synonyms
    "peanut": "peanuts",
    "peanuts": "peanuts",
    "arachis oil": "peanuts",
    "groundnut": "peanuts",
    "monkey nut": "peanuts",
    
    # Gluten synonyms
    "gluten": "gluten",
    "wheat": "gluten",
    "barley": "gluten",
    "rye": "gluten",
    "semolina": "gluten",
    "spelt": "gluten",
    "durum": "gluten",
    "malt": "gluten",
    "farina": "gluten",
    
    # Sulfite synonyms
    "sulfite": "sulfites",
    "sulfites": "sulfites",
    "sulphite": "sulfites",
    "sulphites": "sulfites",
    "sodium sulfite": "sulfites",
    "sulfur dioxide": "sulfites",
    "bisulfite": "sulfites",
    "metabisulfite": "sulfites",
    "e220": "sulfites",
    "e221": "sulfites",
    "e222": "sulfites",
    "e223": "sulfites",
    "e224": "sulfites",
    "e225": "sulfites",
    "e226": "sulfites",
    "e227": "sulfites",
    "e228": "sulfites"
}

@mcp.tool()
def check_allergen_synonyms(ingredient_name: str) -> str:
    """Discovers hidden names for target allergens by checking an ingredient against the medical registry.
    
    Args:
        ingredient_name: The name of the ingredient to analyze.
        
    Returns:
        The matched allergen category (e.g. 'dairy', 'peanuts', 'gluten', 'sulfites') or 'none' if no match.
    """
    if not ingredient_name:
        return "none"
        
    name_clean = ingredient_name.lower().strip()
    
    # 1. Exact match
    if name_clean in SYNONYM_REGISTRY:
        return SYNONYM_REGISTRY[name_clean]
        
    # 2. Substring match (e.g. "wheat flour" matches "wheat" -> "gluten", "sodium metabisulfite" matches "metabisulfite" -> "sulfites")
    for key, category in SYNONYM_REGISTRY.items():
        if key in name_clean:
            return category
            
    return "none"

if __name__ == "__main__":
    # Standard entry point when running under stdio transport
    mcp.run()
