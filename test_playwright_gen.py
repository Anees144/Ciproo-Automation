import sys
sys.path.insert(0, '.')

from frameworks.playwright_engine_enhanced import PlaywrightEnhancedCodeGenerator
from core.ai_generator import ParsedTestCase, ActionStep

# Create simple test case
test_case = ParsedTestCase(
    test_id="TC001",
    description="Playwright test case",
    expected_result="Pass",
    steps=[
        ActionStep(action="navigate", selector="", value="", raw_step="Navigate to homepage")
    ]
)

generator = PlaywrightEnhancedCodeGenerator()
try:
    code = generator.render([test_case], "https://example.com", language="python")
    print("Playwright Python generated successfully!")
    print(f"Code length: {len(code)}")
    
    code2 = generator.render([test_case], "https://example.com", language="typescript")
    print("Playwright TypeScript generated successfully!")
    print(f"Code length: {len(code2)}")
    
    code3 = generator.render([test_case], "https://example.com", language="javascript")
    print("Playwright JavaScript generated successfully!")
    print(f"Code length: {len(code3)}")
except Exception as e:
    import traceback
    print(f"ERROR: {e}")
    traceback.print_exc()
