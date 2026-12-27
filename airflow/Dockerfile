FROM apache/airflow:3.4.1-python3.12
USER root
RUN mkdir -p /opt/assistant && chown airflow:0 /opt/assistant
USER airflow
WORKDIR /opt/assistant
COPY --chown=airflow:0 requirements.txt ./
# Separate virtualenv: Airflow pins its own versions of these libraries
RUN python -m venv .venv && .venv/bin/pip install --no-cache-dir -r requirements.txt
COPY --chown=airflow:0 assistant assistant
COPY --chown=airflow:0 quality quality
COPY --chown=airflow:0 airflow/dags /opt/airflow/dags
