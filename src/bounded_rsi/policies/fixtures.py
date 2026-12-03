"""Synthetic fixture construction belongs to trusted operators, never an optimizer service."""
from bounded_rsi.runtime.models import AgentConfig

def episodes(seed=0,count=48):
    if not 1<=count<=64: raise ValueError('episode count exceeds fixture quota')
    result=[]
    genres=('action','puzzle','strategy',None)
    for index in range(count):
        mixed=(index+seed)%2==0
        tasks=[]
        for offset in range(8):
            genre=genres[(offset+index+seed)%4]
            profile={'genre':genre} if genre else {}
            tasks.append({'input':profile,'truth':profile})
        result.append({'configuration':AgentConfig(workflow='recommend').model_dump(mode='json'),
            'category':'mixed' if mixed else 'unknown',
            'gaps':{'irrelevant_results':1,'missing_preference':1} if mixed else {},
            'tasks':tasks,'seed':seed+index})
    return result
