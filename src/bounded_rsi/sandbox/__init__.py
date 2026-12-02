import asyncio
import time
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.runtime import recommend

class SandboxExecutor:
    """Pure bounded simulator only: no user code, subprocess, network or credentials."""
    def __init__(self, backend='simulator'):
        if backend != 'simulator':
            raise RuntimeError('secure container backend not implemented; refusing fallback')
    async def run(self, configuration, profiles):
        config = AgentConfig.model_validate(configuration)
        if not 1 <= len(profiles) <= 256: raise ValueError('profile quota exceeded')
        async def execute():
            results = []
            latencies = []
            for profile in profiles:
                start = time.monotonic()
                results.append(recommend(config, dict(profile)))
                latencies.append(time.monotonic()-start)
                await asyncio.sleep(0)
            self.last_latencies = latencies
            return results
        return await asyncio.wait_for(execute(), timeout=2)
