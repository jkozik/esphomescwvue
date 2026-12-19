FROM python:3.13-slim
RUN pip install --no-cache-dir pillow==12.* paho-mqtt==2.*
COPY fetch_radar.py /app/fetch_radar.py
USER 1000:1000
CMD ["python", "-u", "/app/fetch_radar.py"]
