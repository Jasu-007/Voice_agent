"""Evaluate the actual live extractor on 10 labeled bilingual examples, without retuning the labels."""
import argparse, json, os, time
from pathlib import Path
from dotenv import load_dotenv
from details import build_live_extractor, Details

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",default="live_extraction_eval.json")
    args=p.parse_args()
    load_dotenv()
    extract=build_live_extractor()
    data=[json.loads(line) for line in Path("data/extraction_examples.jsonl").read_text(encoding="utf-8").splitlines()]
    rows=[]
    for idx,item in enumerate(data,1):
        expected=Details.model_validate(item["output"]).model_dump()
        start=time.perf_counter()
        # Key 1/3 is explicit only for cases with that intent; text still must override initial choice.
        key="3" if expected["intent"]=="reschedule" else "1"
        try:
            actual=extract(item["input"],key).model_dump()
            comparisons={k:expected[k]==actual[k] for k in expected}
            result={"case":idx,"language":"Hindi" if idx>5 else "English","valid_schema":True,
                    "expected":expected,"actual":actual,"exact_fields":comparisons}
        except Exception as exc:
            # Class name only: never include secret-bearing API exceptions.
            result={"case":idx,"language":"Hindi" if idx>5 else "English","valid_schema":False,
                    "expected":expected,"actual":None,"exact_fields":{k:False for k in expected},
                    "error_type":type(exc).__name__}
        result["elapsed_seconds"]=round(time.perf_counter()-start,3)
        rows.append(result)
        print(f"Sample {idx:02d}: {'VALID' if result['valid_schema'] else 'FAILED'}; "
              f"intent match={result['exact_fields']['intent']}; time match={result['exact_fields']['preferred_time']}")
    n=len(rows)
    score={"valid_schema":sum(r["valid_schema"] for r in rows),
           "exact_intent":sum(r["exact_fields"]["intent"] for r in rows),
           "exact_preferred_time":sum(r["exact_fields"]["preferred_time"] for r in rows),
           "full_exact_match":sum(all(r["exact_fields"].values()) for r in rows)}
    payload={"provider":os.getenv("LLM_PROVIDER", "openrouter"), "model":os.getenv("GROQ_MODEL") if os.getenv("LLM_PROVIDER", "openrouter").lower() == "groq" else os.getenv("OPENROUTER_MODEL"),"sample_count":n,"metrics":score,"samples":rows,
             "limitation":"Small hand-labeled synthetic sample; exact string match may penalize valid translation/paraphrase. Not a general accuracy benchmark."}
    Path(args.output).write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(score,indent=2))
if __name__=="__main__":main()
