"""List currently catalogued free tool-call models. No paid route, no API key needed."""
from decimal import Decimal, InvalidOperation
from urllib.request import urlopen, Request
import json

URL="https://openrouter.ai/api/v1/models?supported_parameters=tools"

def free_tool_models(payload:dict)->list[dict]:
    rows=[]
    for model in payload.get("data",[]):
        if not model.get("id","").endswith(":free"):
            continue
        pricing=model.get("pricing",{})
        try:
            if any(Decimal(str(pricing.get(k,"-1")))!=0 for k in ("prompt","completion")) or Decimal(str(pricing.get("request","0")))!=0:
                continue
        except InvalidOperation:
            continue
        if "tools" not in model.get("supported_parameters",[]):
            continue
        rows.append(model)
    return sorted(rows,key=lambda m:m["id"])

if __name__=="__main__":
    with urlopen(Request(URL,headers={"Accept":"application/json"}),timeout=15) as response:
        models=free_tool_models(json.load(response))
    if not models:
        raise SystemExit("No verified zero-price tool-call model returned; do not switch to a paid route.")
    for m in models:
        print(m["id"],"| context",m.get("context_length","unknown"))
