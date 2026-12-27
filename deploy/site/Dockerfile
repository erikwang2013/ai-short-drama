# Static marketing/docs site. Build from the repo root:
#   docker build -f deploy/site/Dockerfile -t ai-short-drama-site .
FROM nginx:1.30-alpine

RUN rm -f /etc/nginx/conf.d/default.conf
COPY deploy/site/nginx.conf /etc/nginx/conf.d/default.conf
COPY site/index.html site/about.html site/changelog.html site/install.html site/usage.html site/404.html site/favicon.svg site/robots.txt site/sitemap.xml site/README.project.md /usr/share/nginx/html/ai-short-drama/
COPY site/en/ /usr/share/nginx/html/ai-short-drama/en/
COPY site/assets/ /usr/share/nginx/html/ai-short-drama/assets/

EXPOSE 80
