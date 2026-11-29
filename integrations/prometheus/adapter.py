import math

def parse_vector(response):
    if response.get("status")!="success" or response.get("data",{}).get("resultType")!="vector": raise ValueError("Expected successful instant vector")
    result=[]
    for row in response["data"]["result"]:
        stamp,value=map(float,row["value"])
        if math.isfinite(stamp) and math.isfinite(value): result.append({"labels":row["metric"],"timestamp":stamp,"value":value})
    return result
