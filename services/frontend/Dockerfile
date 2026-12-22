# Red Hat Universal Base Image: free to pull, and already set up to run under the
# random, non-root user ID that OpenShift gives every pod.
FROM registry.access.redhat.com/ubi9/nginx-126:latest

COPY nginx.conf /etc/nginx/nginx.conf
COPY public /opt/app-root/src/public

EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
