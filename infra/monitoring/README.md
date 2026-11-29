# Local monitoring
The original fixture emits JSONL, has `/metrics`, and measures actual HTTP latency. The Prometheus config in platform is a reference self-scrape only; no OTLP export is wired to the demo.
