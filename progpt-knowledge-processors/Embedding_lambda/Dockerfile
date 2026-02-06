FROM public.ecr.aws/lambda/python:3.10
# FROM public.ecr.aws/lambda/python:3.11-x86_64

WORKDIR ${LAMBDA_TASK_ROOT}

# Copy only necessary files (using .dockerignore)
COPY . .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt --verbose

# Set the CMD correctly
CMD ["app.lambda_handler"]