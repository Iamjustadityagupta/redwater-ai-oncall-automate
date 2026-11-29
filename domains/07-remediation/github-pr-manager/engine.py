def draft(title,body,head,base):
    if not all(isinstance(x,str) and x.strip() for x in (title,body,head,base)) or head==base: raise ValueError("invalid PR")
    return {"title":title,"body":body,"head":head,"base":base,"draft":True,"submitted":False}
