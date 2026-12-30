FROM python:3.12.7-slim-bookworm
WORKDIR /workspace
COPY workspace/ /workspace/
COPY instruction.md /instruction.md
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/workspace
CMD ["python3", "-m", "searchmix", "16927"]
