FROM node:24-alpine

WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .

EXPOSE 80

CMD ["sh", "./docker-entrypoint.sh"]