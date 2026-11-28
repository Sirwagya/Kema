FROM node:22-slim AS build
WORKDIR /srv
COPY package.json package-lock.json* ./
RUN npm ci || npm install
COPY . .
RUN npm run build

FROM node:22-slim
RUN npm install -g serve
COPY --from=build /srv/dist ./dist
EXPOSE 5173
CMD ["serve", "-s", "dist", "-l", "5173"]
