import time

def retry_read(operation, attempts=3, delay=.1):
    if not 1<=attempts<=5: raise ValueError("invalid attempts")
    for i in range(attempts):
        try: return operation()
        except (TimeoutError,ConnectionError):
            if i==attempts-1: raise
            time.sleep(delay*2**i)
