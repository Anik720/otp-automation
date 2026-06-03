FROM node:20-alpine

WORKDIR /app

# Copy package info and install
COPY package.json package-lock.json* ./
RUN npm install

# Copy all source files
COPY . .

# Build the Next.js app
ENV NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_WS_URL=ws://localhost:8000
RUN npm run build

EXPOSE 3000

CMD ["npm", "start"]
