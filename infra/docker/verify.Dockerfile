FROM python:3.12-slim
WORKDIR /verifier
ENV PYTHONDONTWRITEBYTECODE=1 AEGIS_DOCKER_WORKER=1
COPY oncall/__init__.py oncall/repair_rules.py oncall/hackdays.py oncall/docker_contract.py oncall/docker_worker.py ./oncall/
COPY demo/fault-injection/catalog/ ./demo/fault-injection/catalog/
RUN python -B -m oncall.docker_worker --prepare && chmod -R a-w /verifier
USER 65534:65534
EXPOSE 10000
CMD ["python", "-B", "-m", "oncall.docker_worker"]
