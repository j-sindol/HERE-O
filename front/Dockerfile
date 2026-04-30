# Stage 1: Build
FROM node:22-alpine AS builder
WORKDIR /app

ARG VITE_API_TARGET
ENV VITE_API_TARGET=${VITE_API_TARGET}
ARG VITE_API_BASE_URL
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
ARG VITE_WS_URL
ENV VITE_WS_URL=${VITE_WS_URL}
ARG VITE_USE_MOCK=false
ENV VITE_USE_MOCK=${VITE_USE_MOCK}

COPY package*.json ./
RUN npm install --no-audit --no-fund

COPY . .
RUN npm run build

# Stage 2: Serve
FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80
