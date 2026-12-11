FROM node:24-bookworm-slim AS build
WORKDIR /src
COPY dashboard/package.json dashboard/package-lock.json ./
RUN npm ci --ignore-scripts
COPY dashboard/index.html dashboard/tsconfig.json dashboard/vite.config.ts ./
COPY dashboard/src ./src
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.28-alpine
COPY dashboard/nginx.conf /etc/nginx/conf.d/default.conf
COPY dashboard/nginx-http.conf /etc/nginx/forge/listener.conf
COPY --from=build /src/dist /usr/share/nginx/html
