import re
import requests
from shared import config


def _strip_markdown_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _call_cloudflare(prompt: str) -> str:
    model = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    url = f"https://api.cloudflare.com/client/v4/accounts/{config.CF_ACCOUNT_ID}/ai/run/{model}"
    headers = {"Authorization": f"Bearer {config.CF_API_TOKEN}"}
    payload = {
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 2048
    }
    response = requests.post(url, headers=headers, json=payload, timeout=60)
    response.raise_for_status()
    data = response.json()
    resp_content = data["result"]["response"]
    if not isinstance(resp_content, str):
        import json
        resp_content = json.dumps(resp_content)
    return resp_content


def _call_gemini(prompt: str) -> str:
    import google.generativeai as genai
    genai.configure(api_key=config.GEMINI_API_KEY)
    model = genai.GenerativeModel("gemini-2.0-flash")
    response = model.generate_content(prompt)
    return response.text


def _call_anthropic(prompt: str) -> str:
    import anthropic
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    return message.content[0].text


def _call_azure(prompt: str) -> str:
    url = f"{config.AZURE_OPENAI_ENDPOINT.rstrip('/')}/openai/deployments/{config.AZURE_OPENAI_DEPLOYMENT_NAME}/chat/completions?api-version={config.AZURE_OPENAI_API_VERSION}"
    headers = {
        "api-key": config.AZURE_OPENAI_API_KEY,
        "Content-Type": "application/json"
    }
    payload = {
        "messages": [{"role": "user", "content": prompt}]
    }
    response = requests.post(url, headers=headers, json=payload, timeout=60)
    response.raise_for_status()
    data = response.json()
    return data["choices"][0]["message"]["content"]


_PROVIDERS = {
    "cloudflare": _call_cloudflare,
    "azure": _call_azure,
    "gemini": _call_gemini,
    "anthropic": _call_anthropic,
}


def classify(prompt: str) -> str:
    last_error = None
    for provider in config.LLM_PROVIDERS:
        fn = _PROVIDERS.get(provider)
        if fn is None:
            print(f"[llm] Unknown provider: {provider}, skipping")
            continue
        try:
            result = fn(prompt)
            print(f"[llm] Success via {provider}")
            print(f"[llm] DEBUG: fn result type is {type(result)}, repr: {repr(result)[:200]}")
            return _strip_markdown_fences(result)
        except Exception as e:
            print(f"[llm] Provider {provider} failed: {e}")
            last_error = e
    raise RuntimeError(f"All LLM providers failed. Last error: {last_error}")
