FROM node:22-slim

WORKDIR /app

COPY package.json ./
RUN npm install

COPY tsconfig.json tsconfig.app.json tsconfig.node.json ./
COPY vite.config.ts vitest.config.ts ./
COPY index.html ./
COPY src ./src

EXPOSE 5173

CMD ["npm", "run", "dev"]
