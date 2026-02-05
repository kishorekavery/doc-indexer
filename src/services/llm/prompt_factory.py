import json
import re
from pydantic import BaseModel, ValidationError
from utils.prompt_registry import PromptRegistry
from utils.yaml_loader import load_yaml

PROMPT = load_yaml("src/config/prompts.yml")
prompt_registry = PromptRegistry(PROMPT)

class PageClassification(BaseModel):
    is_diagram: bool
    confidence: float
    reason: str

def parse_llm_json(llm_response_text: str) -> PageClassification:
    try:
        # 1. Robust Extraction: Find the substring between the first '{' and last '}'
        # This ignores "Response: ...", "Here is the JSON:", and markdown code blocks.
        match = re.search(r"(\{.*\})", llm_response_text, re.DOTALL)
        
        if not match:
            raise ValueError("No JSON object found in LLM response")
            
        json_str = match.group(1)
        
        # 2. Parse string to dict
        data_dict = json.loads(json_str)
        
        # 3. Validate against Pydantic model
        return PageClassification(**data_dict)

    except (json.JSONDecodeError, ValidationError, ValueError) as e:
        print(f"Parsing Error: {e}")
        print(f"Failed Input: {llm_response_text}")
        # Return safe default
        return PageClassification(
            is_diagram=False, 
            confidence=0.0, 
            reason="Error parsing output"
        )
    
DENSE_PAGE_CHECK_PROMPT = prompt_registry.get("dense_page_check")
DENSE_PAGE_EXTRACTION_PROMPT = prompt_registry.get("dense_page_extraction")

