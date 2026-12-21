FROM python:3.12-alpine

RUN adduser -D -u 10001 appuser
WORKDIR /app
COPY app/ /app/

ENV PORT=8088 LOG_GLOB=/logs/*.log
EXPOSE 8088
USER appuser
CMD ["python", "-I", "server.py"]
