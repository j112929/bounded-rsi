import json
import logging
from bounded_rsi.storage import now

class JSONFormatter(logging.Formatter):
    def format(self,record):
        return json.dumps({'timestamp':now(),'level':record.levelname,'logger':record.name,
            'message':record.getMessage()})

def configure_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())
    logger = logging.getLogger('bounded_rsi')
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
