# syntax=docker/dockerfile:1

FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install
COPY . .
ARG VITE_ARGUS_API_BASE_URL=http://127.0.0.1:8000
ENV VITE_ARGUS_API_BASE_URL=${VITE_ARGUS_API_BASE_URL}
RUN npm run build

FROM nginx:1.27-alpine AS runtime
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=5 \
    CMD wget -q --spider http://127.0.0.1:80 || exit 1
CMD ["nginx", "-g", "daemon off;"]
