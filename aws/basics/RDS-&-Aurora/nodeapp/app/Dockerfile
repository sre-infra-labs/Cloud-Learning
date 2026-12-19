FROM node:20-alpine

WORKDIR /app

# install production dependencies first (better layer caching)
COPY package.json ./
RUN npm install --omit=dev && npm cache clean --force

COPY server.js ./
COPY public ./public

ENV NODE_ENV=production \
    PORT=3000

EXPOSE 3000

# the node image ships a non-root "node" user
USER node

CMD ["node", "server.js"]
