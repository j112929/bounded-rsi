from typing import Protocol
import httpx

class LLMProvider(Protocol):
    async def complete(self, prompt: str, task: str) -> dict: ...

class MockLLM:
    async def complete(self, prompt, task):
        return {'text': 'Deterministic recommendation execution', 'tokens': len((prompt + task).split()), 'cost': 0.0}

class ExternalLLM:
    def __init__(self, settings):
        self.settings = settings

    async def complete(self, prompt, task):
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(self.settings.llm_base_url.rstrip('/') + '/chat/completions',
                headers={'Authorization': f'Bearer {self.settings.llm_api_key}'},
                json={'model': self.settings.llm_model, 'messages': [
                    {'role': 'system', 'content': prompt}, {'role': 'user', 'content': task}], 'max_tokens': 512})
            response.raise_for_status()
            data = response.json()
            return {'text': data['choices'][0]['message']['content'], 'tokens': data.get('usage', {}).get('total_tokens', 0), 'cost': 0.0, 'cost_unknown': True}
