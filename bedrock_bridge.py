"""Bedrock message conversion shared by the desktop adapter and Lambda."""
import base64
import json
import time
from live import LiveError, generate


def require(condition, message):
    if not condition:
        raise LiveError(message,400)


def encode_blocks(parts, *, allow_image=False):
    require(isinstance(parts,list) and parts,"Supply message content blocks.")
    lines=[]
    image=None
    for block in parts:
        require(isinstance(block,dict) and len(block)==1,"Expected a single block type.")
        if isinstance(block.get("text"),str):
            lines.append(block["text"])
        elif "image" in block and allow_image:
            require(image is None,"Only one image is supported.")
            item=block["image"]
            require(isinstance(item,dict) and item.get("format") in ("png","jpeg","webp"),"Unsupported image format.")
            raw=item.get("source",{}).get("bytes")
            if isinstance(raw,bytes):
                raw=base64.b64encode(raw).decode()
            require(isinstance(raw,str) and 0<len(raw)<=11200000,"Supply inline image bytes.")
            image=raw
        else:
            raise LiveError("Use text and one optional final user image. Unsupported Bedrock block.",400)
    return "\n".join(lines),image


def parse(body, hints=False):
    require(isinstance(body,dict),"Expected a JSON body.")
    unsupported=set(body)-{"system","messages","inferenceConfig","requestMetadata"}
    require(not unsupported,"Unsupported Bedrock options: "+", ".join(sorted(unsupported)))
    system=encode_blocks(body["system"])[0] if body.get("system") else ""
    turns=body.get("messages")
    require(isinstance(turns,list) and turns and isinstance(turns[-1],dict) and turns[-1].get("role")=="user","End with a user turn.")
    messages=[]
    image=None
    for n,turn in enumerate(turns):
        require(isinstance(turn,dict) and set(turn)=={"role","content"} and turn["role"] in ("user","assistant"),"Only user and assistant messages are supported.")
        text,image=encode_blocks(turn["content"],allow_image=n==len(turns)-1)
        messages.append({"role":turn["role"],"content":text or "Describe the image."})
    config=body.get("inferenceConfig") or {}
    require(isinstance(config,dict) and not set(config)-{"maxTokens","stopSequences","temperature","topP"},"Unsupported inference settings.")
    if config:
        require(hints,"Enable PRISM_ALLOW_HINTS=1 to accept best-effort inference controls.")
        require(all(isinstance(x,str) and x for x in config.get("stopSequences",[])),"Invalid stop sequences.")
        system+="\nBest-effort generation preferences: "+json.dumps(config)
    return messages,system,image


def converse(body, *, key=None, hints=False):
    started=time.monotonic()
    turns,instruction,image=parse(body,hints)
    if image:
        from sandbox_image import prepare_image
        image=prepare_image(image)
    request=json.dumps({"recent":turns[:-1],"request":turns[-1]["content"]},ensure_ascii=False)
    require(len(request)+len(instruction)<=48000,"Reduce the message history to 48,000 characters.")
    output,counts=generate(request,instruction,key=key,image=image)
    stop="end_turn"
    for marker in body.get("inferenceConfig",{}).get("stopSequences",[]):
        if marker in output:
            output=output.split(marker,1)[0]
            stop="stop_sequence"
    inp=counts.get("promptTokenCount") or (len(request.encode())+len(instruction.encode())+2)//3
    out=counts.get("responseTokenCount") or (len(output.encode())+2)//3
    return {"output":{"message":{"role":"assistant","content":[{"text":output}]}},
            "stopReason":stop,"metrics":{"latencyMs":round((time.monotonic()-started)*1000)},
            "usage":{"inputTokens":inp,"outputTokens":out,"totalTokens":counts.get("totalTokenCount") or inp+out},
            "additionalModelResponseFields":{"provider":"gemini-4-live","estimated":not bool(counts.get("totalTokenCount"))}}


def invoke(body, call):
    require(isinstance(body,dict),"Expected JSON.")
    # Body shape, not a forwarded AWS model name, selects the conversion.
    if "anthropic_version" in body:
        allowed={"messages","system","anthropic_version","max_tokens","temperature","top_p","stop_sequences"}
        require(not set(body)-allowed,"Unsupported Messages fields.")
        turns=[]
        for message in body.get("messages",[]):
            value=message["content"]
            if isinstance(value,str):
                parts=[{"text":value}]
            else:
                require(all(p.get("type")=="text" for p in value),"Text blocks expected.")
                parts=[{"text":p["text"]} for p in value]
            turns.append({"role":message["role"],"content":parts})
        config={dest:body[src] for src,dest in [("max_tokens","maxTokens"),("temperature","temperature"),("top_p","topP"),("stop_sequences","stopSequences")] if src in body}
        req={"messages":turns,"inferenceConfig":config}
        if body.get("system"):
            req["system"]=[{"text":body["system"]}] if isinstance(body["system"],str) else [{"text":x["text"]} for x in body["system"]]
        answer=call(req)
        usage=answer["usage"]
        return {"id":"msg_prism","type":"message","role":"assistant","model":"gemini-4-live",
                "content":[{"type":"text","text":answer["output"]["message"]["content"][0]["text"]}],
                "stop_reason":answer["stopReason"],"stop_sequence":None,
                "usage":{"input_tokens":usage["inputTokens"],"output_tokens":usage["outputTokens"]}}
    if "inputText" in body:
        require(set(body)<={"inputText","textGenerationConfig"},"Unsupported Titan fields.")
        config=dict(body.get("textGenerationConfig",{}))
        if "maxTokenCount" in config:
            config["maxTokens"]=config.pop("maxTokenCount")
        res=call({"messages":[{"role":"user","content":[{"text":body["inputText"]}]}],"inferenceConfig":config})
        return {"inputTextTokenCount":res["usage"]["inputTokens"],"results":[{"outputText":res["output"]["message"]["content"][0]["text"],"tokenCount":res["usage"]["outputTokens"],"completionReason":"FINISH"}]}
    if "messages" in body and str(body.get("schemaVersion","messages-v1"))=="messages-v1":
        return call({k:v for k,v in body.items() if k!="schemaVersion"})
    raise LiveError("Supported InvokeModel shapes: Claude Messages, Nova text messages and Titan Text.",400)
