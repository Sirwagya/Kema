FROM node:22-slim AS build
WORKDIR /srv
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Leave empty to use the same-origin /api proxy below. Set it (build-time) to
# call a separately hosted backend directly; then add the frontend origin to the
# backend's ALLOWED_ORIGINS.
ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

FROM nginx:1.27-alpine
# nginx renders /etc/nginx/templates/*.template with the environment at start,
# so PORT and BACKEND_URL are runtime settings (Railway injects PORT).
ENV PORT=5173 BACKEND_URL=http://backend:8000
COPY --from=build /srv/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/templates/default.conf.template
EXPOSE 5173
