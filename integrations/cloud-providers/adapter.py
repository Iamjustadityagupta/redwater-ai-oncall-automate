def deployment_event(provider,service,revision,timestamp):
    if provider not in {"aws","azure","gcp"}: raise ValueError("unsupported provider")
    return {"provider":provider,"service":service,"revision":revision,"timestamp":timestamp,"read_only":True}
