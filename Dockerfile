# Use the official Python image as the base image
FROM python:3.14-slim

# Set the working directory in the container
WORKDIR /app

# Copy the requirements file into the container
COPY requirements_docker.txt .

# Install the dependencies
RUN pip install --no-cache-dir -r requirements_docker.txt

# Copy the application into the container (see .dockerignore)
COPY . .

# Run as an unprivileged user, not root. The app writes caches and result
# files below /app, so it owns that folder.
RUN useradd --create-home --uid 10001 fairer && chown -R fairer:fairer /app
USER fairer

# Set environment variable to unbuffer Python output
ENV PYTHONUNBUFFERED=1

# Expose the port that Streamlit uses
EXPOSE 8501

# Run the Streamlit application
ENV BASE_URL_PATH=""
CMD ["sh", "-c", "streamlit run main.py --server.port=8501 --server.address=0.0.0.0 ${BASE_URL_PATH:+--server.baseUrlPath=$BASE_URL_PATH}"]
