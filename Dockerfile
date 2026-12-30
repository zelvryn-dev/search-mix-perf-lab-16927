FROM python:3.12.7-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/workspace
WORKDIR /workspace
COPY requirements.lock /workspace/requirements.lock
RUN pip install --no-cache-dir -r requirements.lock
COPY workspace/ /workspace/
COPY workspace/fixtures/ /workspace/fixtures/
COPY db/init/ /workspace/db/init/
COPY instruction.md /workspace/instruction.md
CMD ["python3", "-m", "searchmix", "serve"]
