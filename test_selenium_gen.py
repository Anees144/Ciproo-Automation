import sys
sys.path.insert(0, '.')

from frameworks.selenium_engine_enhanced import SeleniumEnhancedCodeGenerator
from core.ai_generator import ParsedTestCase, ActionStep

# Create simple test cases
test_case = ParsedTestCase(
    test_id="TC001",
    description="Test case 1",
    expected_result="Pass",
    steps=[
        ActionStep(action="navigate", selector="", value="", raw_step="Navigate to homepage")
    ]
)

generator = SeleniumEnhancedCodeGenerator()
try:
    code = generator.render([test_case], "https://example.com")
    print("Generated successfully!")
    print(f"Code length: {len(code)}")
    print("First 1000 chars:")
    print(code[:1000])
except Exception as e:
    import traceback
    print(f"ERROR: {e}")
    traceback.print_exc()
