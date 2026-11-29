from threading import Lock
class Budget:
    def __init__(self,limit): self.limit=limit; self.used=0; self.lock=Lock()
    def reserve(self,amount):
        with self.lock:
            if type(amount) is not int or amount<0 or self.used+amount>self.limit: raise RuntimeError("model budget exceeded")
            self.used+=amount
