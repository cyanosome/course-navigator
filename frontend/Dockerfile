# syntax=docker/dockerfile:1

FROM node:24-alpine AS builder

WORKDIR /frontend_app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

ARG VITE_APP_COMMIT=""
ENV VITE_APP_COMMIT=${VITE_APP_COMMIT}

RUN npm run build

FROM nginxinc/nginx-unprivileged:alpine AS runtime

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /frontend_app/dist /usr/share/nginx/html

EXPOSE 8080

USER 101:101

CMD ["nginx", "-g", "daemon off;"]
