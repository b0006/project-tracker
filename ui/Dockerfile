FROM node:22-slim

WORKDIR /app

# Install against the committed lockfile, like CI and Dockerfile.prod. `npm install`
# alone re-resolves the tree and hits an npm 10 arborist bug ("Cannot read properties
# of null (reading 'edgesOut')") on this dependency set.
COPY package.json package-lock.json ./
RUN npm ci

COPY tsconfig.json tsconfig.app.json tsconfig.node.json ./
COPY vite.config.ts vitest.config.ts ./
COPY index.html ./
COPY src ./src

EXPOSE 5173

CMD ["npm", "run", "dev"]
