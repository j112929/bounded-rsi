FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . && useradd --uid 10001 --create-home rsi && mkdir /data && chown rsi /data
COPY policies ./policies
RUN chmod 0555 /app/policies && chmod 0444 /app/policies/*.yaml
USER rsi
ENV DATABASE_URL=sqlite:////data/rsi.db
EXPOSE 3000
CMD ["uvicorn", "bounded_rsi.api:from_env", "--factory", "--host", "0.0.0.0", "--port", "3000", "--workers", "1"]
