"""Step 1: the model client answers offline through the scripted stand-in, and the ledger counts its tokens."""
import os
import sys
from pathlib import Path

os.environ["LLM_PROVIDER"] = "scripted"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import llm  # noqa: E402


def test_scripted_call_needs_no_network_and_is_counted():
    llm.LEDGER.reset()
    resp = llm.complete([{"role": "system", "content": 'Introduce yourself as: "I am Moeen, the ERP AI assistant."'},
                         {"role": "user", "content": "Who are you?"}], provider="scripted")
    assert "ai assistant" in llm.text(resp).lower()
    assert llm.LEDGER.calls == 1 and llm.LEDGER.input_tokens > 0
