# ListMates web app: built with Node, served by nginx. Build from the repository root:
#   docker build -t listmates-frontend frontend
# The app calls the API at the same address (/api/v1, /health), so in the cluster the Ingress
# sends those paths to the backend and everything else here.

# --- Build ------------------------------------------------------------------------------------
FROM node:22-alpine AS build
WORKDIR /app

# Dependencies first, so a code change does not reinstall them.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

# --- Serve ------------------------------------------------------------------------------------
FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
