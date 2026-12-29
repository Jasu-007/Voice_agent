"""Synthetic examples only. Offline extractor intentionally supports only these fixtures."""
from details import Details

def fixture_extract(reply: str, key: str) -> Details:
    fields = dict(intent="unknown", appliance_problem=None, landmark=None, preferred_time=None,
                  urgent=False, question=None)
    fixtures = {
        "Actually, I will not be home": {"intent":"unavailable"},
        "Come sometime after lunch, maybe": {"intent":"reschedule"},
        "Please reschedule to 11:00; washer leaks; near market": {
            "intent":"reschedule","preferred_time":"11:00","appliance_problem":"washer leaks","landmark":"market"},
        "How much will the repair cost?":{"intent":"question","question":"How much will the repair cost?"},
        "Fridge not cooling, near market, 09:00 works":{
            "intent":"confirm","preferred_time":"09:00","appliance_problem":"fridge not cooling","landmark":"market"},
        "AC not cooling, next to park, 11:00 works":{
            "intent":"confirm","preferred_time":"11:00","appliance_problem":"AC not cooling","landmark":"park"},
        "What is the inspection fee?":{"intent":"question","question":"What is the inspection fee?"},
    }
    if reply not in fixtures:
        raise ValueError("fixture not supported; use live extraction for arbitrary input")
    fields.update(fixtures[reply])
    return Details(**fields)

CASES = [
    ("C01","7","", "invalid_key"),
    ("C02",None,"", "no_answer"),
    ("C03","1","Actually, I will not be home","clarification_needed"),
    ("C04","3","Come sometime after lunch, maybe","clarification_needed"),
    ("C05","3","Please reschedule to 11:00; washer leaks; near market","slot_full"),
    ("C06","1","There is a burning smell","urgent"),
    ("C07","1","How much will the repair cost?","unknown_faq"),
    ("C08","1","Do not call me again","opt_out"),
    ("C09","2","","cancelled"),
    ("C10","1","AC not cooling, next to park, 11:00 works","confirmed"),
]
