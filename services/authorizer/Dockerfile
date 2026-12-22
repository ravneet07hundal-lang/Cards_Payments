# Red Hat Universal Base Image: free to pull, and already set up to run under the
# random, non-root user ID that OpenShift gives every pod.
FROM registry.access.redhat.com/ubi9/python-312:latest

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

EXPOSE 8080
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
