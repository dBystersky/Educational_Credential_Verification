FROM node:22-alpine

WORKDIR /app

# npm ci (not install) so every teammate and every rebuild gets exactly the
# tree in package-lock.json.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev"]
