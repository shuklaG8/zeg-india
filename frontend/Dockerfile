FROM node:24-alpine

WORKDIR /app

# Copy dependency configs
COPY package*.json ./

# Install npm packages
RUN npm install

# Copy project source code
COPY . .

# Expose Vite default dev port
EXPOSE 5173

# Start development server on all interfaces (0.0.0.0) for Docker access
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
