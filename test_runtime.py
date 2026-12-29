import io
import json
from unittest import TestCase
from unittest.mock import patch
import bedrock_bridge
import lambda_handler
from prism_runtime import PrismRuntime
from botocore.exceptions import ClientError


class LocalLambda:
    def invoke(self,**kwargs):
        event=json.loads(kwargs['Payload'])
        self.event=event
        reply=lambda_handler.handler(event,None)
        return {'Payload':io.BytesIO(json.dumps(reply).encode())}


class RuntimeContract(TestCase):
    def setUp(self):
        self.fake=LocalLambda()
        self.runtime=PrismRuntime("prism",client=self.fake,memory_turns=2)
        self.prompt=dict(modelId="vendor.alias",messages=[{"role":"user","content":[{"text":"make something"}]}])
        creds=patch.object(lambda_handler,"credential",return_value="example")
        stub=patch.object(bedrock_bridge,"generate",return_value=("Prism",{}))
        creds.start()
        self.model=stub.start()
        self.addCleanup(creds.stop)
        self.addCleanup(stub.stop)

    def test_conversation_with_retention(self):
        reply=self.runtime.converse(**self.prompt)
        self.assertEqual(reply["output"]["message"]["content"][0]["text"],"Prism")
        self.runtime.converse(**self.prompt)
        self.assertEqual(len(self.fake.event["input"]["messages"]),3)
        self.runtime.reset()
        self.assertFalse(self.runtime.history)
        self.assertNotIn("example",json.dumps(self.fake.event))

    def test_converse_stream(self):
        answer=list(self.runtime.converse_stream(**self.prompt)["stream"])
        self.assertEqual(answer[1]["contentBlockDelta"]["delta"]["text"],"Prism")
        self.assertIn("usage",answer[-1]["metadata"])

    def test_native_formats(self):
        with patch.dict("os.environ",{"ALLOW_HINTS":"true"}):
            msgs={"anthropic_version":"bedrock-2023-05-31","messages":[{"role":"user","content":"hi"}],"max_tokens":90}
            for query,key in [(msgs,"content"),({"inputText":"What is the time?"},"results"),({"messages":self.prompt["messages"],"schemaVersion":"messages-v1"},"output")]:
                value=self.runtime.invoke_model(modelId="alias",body=json.dumps(query).encode())
                self.assertIn(key,json.loads(value["body"].read()))

    def test_content_policy(self):
        for extra in [{"guardrailConfig":{"guardrailIdentifier":"x"}},{"toolConfig":{}},{"inferenceConfig":{"temperature":.5}}]:
            with self.assertRaises(ClientError) as error:
                self.runtime.converse(**self.prompt,**extra)
            self.assertEqual(error.exception.response["Error"]["Code"],"ValidationException")
        self.model.assert_not_called()

    def test_invalid_event(self):
        for obj in [None,{},{"operation":"execute"},{"operation":"converse","input":{"messages":[{}]}}]:
            self.assertEqual(lambda_handler.handler(obj,None)["statusCode"],400)

    def test_local_invoke(self):
        from fastapi.testclient import TestClient
        import app
        with patch.object(app,'generate',return_value=("local test",{})):
            res=TestClient(app.app).post("/model/vendor.example/invoke",json={"inputText":"Any text"})
            self.assertEqual(res.json()["results"][0]["outputText"],"local test")
