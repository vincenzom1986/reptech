# Build di produzione: compila la SPA e la serve con nginx (proxy /api -> backend).
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
# Template: l'immagine nginx sostituisce ${BACKEND_URL} all'avvio (solo variabili definite,
# quindi $uri, $host ecc. restano di nginx).
ENV BACKEND_URL=http://backend:8000
COPY nginx.conf /etc/nginx/templates/default.conf.template
EXPOSE 80
