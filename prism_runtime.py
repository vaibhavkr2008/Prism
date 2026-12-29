"""Boto3-shaped client for private Lambda invokes. Requires boto3."""
import base64
import io
import json

from botocore.exceptions import ClientError
from botocore.response import StreamingBody


def inline(value):
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    raise TypeError("Unsupported data type")


def events(reply):
    yield {"messageStart":{"role":"assistant"}}
    text=reply["output"]["message"]["content"][0]["text"]
    for offset in range(0,len(text),320):
        yield {"contentBlockDelta":{"contentBlockIndex":0,"delta":{"text":text[offset:offset+320]}}}
    yield {"contentBlockStop":{"contentBlockIndex":0}}
    yield {"messageStop":{"stopReason":reply["stopReason"]}}
    yield {"metadata":{"usage":reply["usage"],"metrics":reply["metrics"]}}


class PrismRuntime:
    def __init__(self, function_name, *, region_name=None, client=None, memory_turns=0):
        if type(memory_turns) is not int or not 0<=memory_turns<=64:
            raise ValueError("memory_turns must be an integer between 0 and 64")
        if client is None:
            import boto3
            from botocore.config import Config
            client=boto3.client("lambda",region_name=region_name,config=Config(read_timeout=220,connect_timeout=8,
                retries={"mode":"adaptive","total_max_attempts":1}))
        self.client=client
        self.function=function_name
        self.memory_turns=memory_turns
        self.history=[]

    def reset(self):
        self.history.clear()

    def _call(self, operation, model, data):
        payload=json.dumps({"modelId":model,"operation":operation,"input":data},default=inline).encode()
        if len(payload)>5_500_000:
            raise ValueError("Reduce the inline image or conversation to under 5.5 MB.")
        result=self.client.invoke(FunctionName=self.function,InvocationType="RequestResponse",Payload=payload)
        if result.get("FunctionError"):
            raise RuntimeError("Lambda invocation failed. Inspect the function logs.")
        obj=json.loads(result["Payload"].read())
        status=obj["statusCode"]
        if status!=200:
            code={400:"ValidationException",413:"ValidationException",429:"ThrottlingException",504:"ModelTimeoutException"}.get(status,"ModelErrorException")
            raise ClientError({"Error":{"Code":code,"Message":obj["error"]},"ResponseMetadata":{"HTTPStatusCode":status}},operation)
        return obj["body"]

    def converse(self,*,modelId,messages,**kwargs):
        turns=self.history+messages if self.memory_turns else messages
        answer=self._call("converse",modelId,{"messages":turns,**kwargs})
        if self.memory_turns:
            from copy import deepcopy
            self.history=deepcopy((turns+[answer["output"]["message"]])[-2*self.memory_turns:])
            for turn in self.history:
                turn["content"]=[block for block in turn["content"] if "text" in block] or [{"text":"[prior attachment]"}]
        return answer

    def converse_stream(self,**kwargs):
        return {"stream":events(self.converse(**kwargs))}

    def invoke_model(self,*,modelId,body,contentType="application/json",accept="application/json",**kwargs):
        if kwargs or contentType!="application/json" or accept not in ("application/json","*/*"):
            raise ValueError("Use JSON with no extra InvokeModel parameters.")
        if hasattr(body,"read"):
            body=body.read()
        raw=self._call("invoke_model",modelId,json.loads(body))
        data=json.dumps(raw).encode()
        return {"body":StreamingBody(io.BytesIO(data),len(data)),"contentType":"application/json"}
