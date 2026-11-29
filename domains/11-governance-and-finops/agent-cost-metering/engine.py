from decimal import Decimal

def estimate(input_tokens,output_tokens,input_per_million,output_per_million):
    values=[Decimal(str(v)) for v in (input_tokens,output_tokens,input_per_million,output_per_million)]
    if any(not v.is_finite() or v<0 for v in values): raise ValueError("invalid usage")
    return (values[0]*values[2]+values[1]*values[3])/Decimal(1000000)
