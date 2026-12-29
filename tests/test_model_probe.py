import unittest
from model_probe import free_tool_models
class FreeModels(unittest.TestCase):
    def test_only_free_explicit_tools(self):
        def model(id,prompt="0",completion="0",params=None,request="0"):
            return {"id":id,"pricing":{"prompt":prompt,"completion":completion,"request":request},
                    "supported_parameters":params if params is not None else ["tools"]}
        rows=free_tool_models({"data":[model("ok:free"),model("paid:free",prompt="0.00001"),
            model("not:free",params=[]),model("router",prompt="-1"),model("request:free",request="0.1")]})
        self.assertEqual([m["id"] for m in rows],["ok:free"])
if __name__=="__main__":unittest.main()
