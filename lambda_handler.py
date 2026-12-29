"""Private Lambda Invoke entry. No web URL, user data logs or shared session state."""
import json
import os
import time

from live import LiveError
from bedrock_bridge import converse,invoke,require

_cached = None


def credential():
    global _cached
    if _cached and time.monotonic() < _cached[0]:
        return _cached[1]
    import boto3
    secret = boto3.client("secretsmanager").get_secret_value(SecretId=os.environ["KEY_SECRET_ARN"])["SecretString"]
    if secret.startswith("{"):
        secret=json.loads(secret)["GEMINI_API_KEY"]
    _cached=(time.monotonic()+300,secret.strip())
    return _cached[1]


def handler(event,context):
    global _cached
    try:
        require(isinstance(event,dict),"Use a Prism invocation object.")
        body=event.get("input",{})
        require(isinstance(body,dict),"Expected a JSON input object.")
        op=event.get("operation")
        require(op in ("converse","invoke_model"),"Unsupported operation.")
        require(len(json.dumps(body,ensure_ascii=False).encode())<5_500_000,"Request exceeds 5.5 MB.")
        def call(req):
            return converse(req,key=credential(),hints=os.environ.get("ALLOW_HINTS")=="true")
        result=call(body) if op=="converse" else invoke(body,call)
        if len(json.dumps(result).encode())>5_500_000:
            raise LiveError("Response exceeds Lambda payload budget.",413)
        return {"statusCode":200,"body":result}
    except LiveError as err:
        if err.status in (401,403):
            _cached=None
        return {"statusCode":err.status,"error":str(err)}
    except (TypeError,AttributeError,KeyError,ValueError):
        return {"statusCode":400,"error":"Check the request structure and secret format."}
    except Exception:
        return {"statusCode":503,"error":"Check Lambda configuration, secret access and Gemini connectivity."}
