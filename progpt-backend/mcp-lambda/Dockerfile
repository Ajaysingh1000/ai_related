FROM public.ecr.aws/lambda/python:3.10

WORKDIR /var/task

RUN yum install -y git && yum clean all

COPY requirement_mcp.txt .

# Install normally so console scripts are created
RUN pip install --no-cache-dir -r requirement_mcp.txt
RUN pip install --no-cache-dir awslabs.aws-documentation-mcp-server


# Ensure Lambda sees the binaries
ENV PATH="/var/lang/bin:/usr/local/bin:${PATH}"

COPY lambda_function.py .

CMD ["lambda_function.lambda_handler"]

# Pre-cache the MCP server (optional but speeds up first run)
# RUN uvx --version && \
#     uvx awslabs.aws-documentation-mcp-server@latest --help || true