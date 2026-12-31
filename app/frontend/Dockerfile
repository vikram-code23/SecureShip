
FROM nginxinc/nginx-unprivileged:alpine

USER root

# Update vulnerable Alpine packages
RUN apk upgrade --no-cache

# Public website
COPY index.html /usr/share/nginx/html/index.html
COPY styles.css /usr/share/nginx/html/styles.css
COPY script.js /usr/share/nginx/html/script.js

# Admin dashboard
COPY admin.html /usr/share/nginx/html/admin.html
COPY admin.css /usr/share/nginx/html/admin.css
COPY admin.js /usr/share/nginx/html/admin.js

USER nginx

EXPOSE 8080

CMD ["nginx", "-g", "daemon off;"]
