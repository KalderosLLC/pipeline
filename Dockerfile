FROM python:3.11-slim

WORKDIR /app

# Copy the Python script
COPY load_data.py .

# Create necessary directories for volumes
RUN mkdir -p /app/database /app/data

# Set environment variables
ENV DB_PATH=/app/database/covered_entities.db
ENV JSON_FILE=/app/data/COVERED_ENTITIES_DAILY_EXPORT.JSON

# Run the script when container starts
CMD ["python3", "load_data.py"]
