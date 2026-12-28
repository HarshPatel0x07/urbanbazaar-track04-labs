FROM python:3.14-slim
WORKDIR /app
COPY . .
RUN pip install .
CMD ub-loader tests/data/slice20.jsonl --config config/ub_loader.toml
