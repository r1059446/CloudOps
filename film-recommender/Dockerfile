FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 appuser

COPY --chown=10001:10001 app ./app
COPY --chown=10001:10001 data ./data

# Offline evaluatie (baseline vs. gepersonaliseerd) één keer tijdens de build.
# Het dashboard leest data/evaluation.json, zodat de container in Azure dit niet
# bij elke (koude) start opnieuw moet uitrekenen.
RUN python -m app.evaluation --json data/evaluation.json

USER 10001:10001

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
