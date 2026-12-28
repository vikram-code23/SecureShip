
FROM nginxinc/nginx-unprivileged:alpine

COPY index.html /usr/share/nginx/html/index.html
COPY styles.css /usr/share/nginx/html/styles.css
COPY script.js /usr/share/nginx/html/script.js

USER nginx

EXPOSE 8080

CMD ["nginx", "-g", "daemon off;"]
