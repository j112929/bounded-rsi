ARG BASE_IMAGE=bounded-rsi:isolated
FROM ${BASE_IMAGE}
USER root
COPY --chmod=0444 judge.py /judge/judge.py
RUN chmod 0555 /judge
USER 65534:65534
ENTRYPOINT ["python", "-B", "/judge/judge.py"]
