# Prism for AWS Lambda

This add-on keeps the common Boto3 call pattern. A private, IAM-authorized Lambda invocation goes to Secrets Manager for the Gemini key and opens a Gemini Live WebSocket. The response comes back in the selected Bedrock-style envelope. Requests go to Google and can consume the caller's Gemini project quota. No Prism HTTP server is required in AWS.

## Deploy the beta

Use the x86-64 Python 3.12 Lambda ZIP for a manual deployment or AWS SAM for a managed stack. The adapter does not create a public function URL. This repository contains no deployment credentials.

1. In your AWS region, create a Secrets Manager secret named e.g. `prism/gemini` with the plain Gemini API key or JSON containing `GEMINI_API_KEY`. Keep the ARN. The runtime caches its value for five minutes per execution environment.
2. Install Python 3.12, pip and AWS SAM CLI. With this repository checked out, run the following from its root. The build prepares Linux x86-64 wheels on the build host.
3. In the guided prompts, supply the ARN for `GeminiSecretArn`, use the same AWS region, and review the change set. Keep `AllowHints=false` for strict rejection of unsupported inference settings.
4. Grant the caller `lambda:InvokeFunction` on the returned function ARN. The runtime role needs `secretsmanager:GetSecretValue` on the specified secret. With a customer-managed KMS key, configure access to decrypt that secret as well. Gemini must be reachable over outbound TLS. VPC deployments need egress.

```powershell
python lambda/build.py
sam validate --template-file lambda/template.yaml
sam deploy --template-file lambda/template.yaml --guided --stack-name prism-beta
```

For manual upload, set handler `lambda_handler.handler`, Python 3.12, x86-64, 512 MB, 150 seconds, and environment variable `KEY_SECRET_ARN` set to your secret ARN. The SAM template uses these defaults. The function package contains the provider, converter, image support and dependencies. Install boto3 on the calling machine and put [prism_runtime.py](../prism_runtime.py) in your Python project.

## Migrate a Python client

```python
import os
import boto3
from prism_runtime import PrismRuntime

if os.getenv("PRISM_FUNCTION"):
    runtime = PrismRuntime(os.environ["PRISM_FUNCTION"], region_name="us-east-1")
else:
    runtime = boto3.client("bedrock-runtime", region_name="us-east-1")

response = runtime.converse(
    modelId="your-existing-model-id",
    messages=[{"role":"user","content":[{"text":"Describe a bounded work queue."}]}],
)
print(response["output"]["message"]["content"][0]["text"])
```

Leave `PRISM_FUNCTION` unset to retain AWS Bedrock routing. Set it to the function ARN for Gemini. Prism accepts the original model ID for compatibility and routes to Gemini 4 Live. Choose a single region for the Lambda client and function. This is a client substitution, with IAM Lambda permissions in place of Bedrock invocation permissions.

### What is covered

| Method | Supported in this beta |
| --- | --- |
| `converse` | System text, user/assistant messages, one final user image, latency and usage. Usage is estimated when the provider omits it. |
| `invoke_model` | Text-only Anthropic Messages, Nova messages-v1 and Titan Text bodies. JSON input and a readable botocore StreamingBody. |
| `converse_stream` | Buffered event iterator with assistant, delta, stop, and metadata events after generation finishes. |
| `memory_turns=4` | Optional bounded text history in one Python client. Submit only new turns in this mode. Use a separate client per conversation and call `reset()` to clear it. Default is stateless. |

Strict mode rejects inference settings with no equivalent. Claude Messages normally requires max_tokens. To accept max-token, temperature, top-p and stop-sequence preferences as generation hints, set SAM parameter `AllowHints=true` or set `ALLOW_HINTS=true` for a manual Lambda upload. For the local adapter set `PRISM_ALLOW_HINTS=1`. Hints do not guarantee token caps or identical sampling. Supported stop markers are applied after generation by the Lambda adapter.

```python
import json
reply = runtime.invoke_model(
    modelId="amazon.titan-text-express-v1",
    contentType="application/json",
    body=json.dumps({"inputText":"List three test cases."}),
)
print(json.loads(reply["body"].read())["results"][0]["outputText"])
```

### Boundaries and maintenance

- This beta covers request formats. Bedrock Agents, Knowledge Bases, embeddings, guardrails, tool protocols, true provider-side token streaming, and provider-specific reasoning fields need separate integrations. Unsupported guardrails and tool settings return validation errors.
- Use inline text and at most one inline JPEG, PNG or WebP on the last turn. Limit the serialized event to 5.5 MB after base64 expansion and the prompt to 48,000 characters. No S3 dereferencing. Use one caller-side client per user. Default history length is zero, with no persistent user history in Lambda.
- The desktop budget queue, Redis, embedding model and SQLite index are local features. For horizontally scaled invocations, set concurrency for your own project quota. Pass only relevant excerpts in messages, preserve row IDs and keep aggregate queries in your database.
- The private function is packaged for the stated runtime. The automated tests exercise request parsing and the full client-to-handler path with a simulated AWS invocation and Gemini transport. No production deployment or billing setup is part of this release.
- Check [AWS Converse](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html), [Lambda ZIP packaging](https://docs.aws.amazon.com/lambda/latest/dg/python-package.html), and [AWS Secrets Manager](https://docs.aws.amazon.com/secretsmanager/latest/userguide/retrieving-secrets-python-sdk.html).
