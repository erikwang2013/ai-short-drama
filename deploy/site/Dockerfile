# Static marketing/docs site. Build from the repo root:
#   docker build -f deploy/site/Dockerfile -t ai-short-drama-site .
FROM nginx:1.30-alpine

RUN rm -f /etc/nginx/conf.d/default.conf
COPY deploy/site/nginx.conf /etc/nginx/conf.d/default.conf
COPY site/ /usr/share/nginx/html/ai-short-drama/

EXPOSE 80
