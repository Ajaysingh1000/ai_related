FROM public.ecr.aws/lambda/python:3.10

WORKDIR ${LAMBDA_TASK_ROOT}

# Copy only necessary files (using .dockerignore)
COPY . .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Set the CMD correctly
CMD ["app.lambda_handler"]

# FROM public.ecr.aws/lambda/python:3.10

# # Copy files to Lambda's default working directory
# COPY app.py requirements.txt ./

# # Install dependencies
# RUN pip install --no-cache-dir -r requirements.txt

# # Add environment variables (for local testing)
# COPY .env .  # Remove in production

# # Set handler correctly
# CMD ["app.lambda_handler"]

# FROM public.ecr.aws/lambda/python:3.10


# WORKDIR /app


# COPY . .

# RUN pip install --no-cache-dir -r requirements.txt

# CMD ["app.lambda_handler"]


# # test.sh
# #!/bin/bash

# # This script is used to test the Docker container locally
# # docker build -t preprocessing-lambda .
# # docker run -p 9000:8080 preprocessing-lambda --env-file .env