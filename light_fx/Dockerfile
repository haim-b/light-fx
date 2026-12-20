ARG BUILD_FROM
FROM ${BUILD_FROM}

WORKDIR /opt/light_fx
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt

COPY app ./app

ENV PYTHONUNBUFFERED=1
# with-contenv passes the Supervisor's environment (SUPERVISOR_TOKEN) through the s6 init.
CMD [ "/command/with-contenv", "python3", "-m", "app.main" ]
