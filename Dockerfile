FROM python:3.9-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code
COPY . .

# Expose the port
EXPOSE 4000

# (Optional) The command can also be set here instead of docker-compose
# CMD ["gunicorn", "--workers", "4", "--bind", "0.0.0.0:4000", "app:app"]