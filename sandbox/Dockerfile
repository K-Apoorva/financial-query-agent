# The container that runs model-written pandas code. See tools/sandbox.py.
# Build: docker build -t nlq-sandbox sandbox
FROM python:3.12-slim
# Same pandas and numpy versions as requirements.txt, so results match.
RUN pip install --no-cache-dir pandas==3.0.2 numpy==2.4.4
COPY runner.py /runner.py
USER 65534:65534
ENTRYPOINT ["python", "-I", "/runner.py"]
