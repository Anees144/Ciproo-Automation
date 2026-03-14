import sys
sys.path.insert(0, '.')

from frameworks.cypress_engine_enhanced import CypressEnhancedCodeGenerator
from core.ai_generator import ParsedTestCase, ActionStep

# Create simple test case
test_case = ParsedTestCase(
    test_id="TC001",
    description="Cypress test case",
    expected_result="Pass",
    steps=[
        ActionStep(action="navigate", selector="", value="", raw_step="Navigate to homepage")
    ]
)

generator = CypressEnhancedCodeGenerator()
try:
    code = generator.render([test_case], "https://example.com", language="javascript")
    print("Cypress JavaScript generated successfully!")
    print(f"Code length: {len(code)}")
    
    code2 = generator.render([test_case], "https://example.com", language="typescript")
    print("Cypress TypeScript generated successfully!")
    print(f"Code length: {len(code2)}")
except Exception as e:
    import traceback
    print(f"ERROR: {e}")
    traceback.print_exc()
