FROM python:3.12.7-slim-bookworm
WORKDIR /workspace
COPY workspace/ /workspace/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/workspace
CMD ["python3", "-m", "searchmix", "16927"]
