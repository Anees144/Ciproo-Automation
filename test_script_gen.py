import sys
import pandas as pd
import traceback as tb
sys.path.insert(0, '.')

from backend.execution_engine import ExecutionEngine

# Create a minimal test DataFrame
test_data = {
    'Test_Case_ID': ['TC001'],
    'Description': ['Test case 1'],
    'Expected_Result': ['Pass'],
    'Steps': ['Navigate to homepage, Click button, Verify visible']
}
df = pd.DataFrame(test_data)

engine = ExecutionEngine()
try:
    ok, msg, code, meta = engine.generate_professional_script(
        engine="selenium",
        cases_df=df,
        base_url="https://example.com",
        browser="chrome",
        script_language="python"
    )
    print(f"Success: {ok}")
    print(f"Message: {msg}")
    if code:
        print(f"Code generated: {len(code)} characters")
        print("First 500 chars:")
        print(code[:500])
except Exception as e:
    print(f"ERROR: {e}")
    tb.print_exc()

