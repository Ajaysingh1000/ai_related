# ---- Single-Stage Dockerfile: Final Version ----
# This version corrects the missing Tesseract language data file.
FROM mcr.microsoft.com/playwright/python:v1.55.0-jammy

# Step 2: Switch to the root user to install system dependencies.
USER root

# Step 3: Install all necessary dependencies for building Tesseract from source.
# Using apt-get for this Debian-based image.
RUN apt-get update && apt-get install -y --no-install-recommends \
    # Build tools for compiling from source
    build-essential \
    pkg-config \
    autoconf \
    automake \
    libtool \
    # Image library development headers (required by Leptonica/Tesseract)
    libpng-dev \
    libjpeg-dev \
    libtiff-dev \
    zlib1g-dev \
    libreoffice \
    # libgl1-mesa-glx libglib2.0-0 libsm6 libxext6 ffmpeg \
    # Provides tools like 'pdftoppm' for pdf2image to work
    poppler-utils \
    pandoc \
    # Utilities for downloading and extracting source code
    wget \
    tar && \
    # Clean up the apt cache to reduce final image size
    rm -rf /var/lib/apt/lists/*

# Step 4: Set a temporary working directory for the build process.
WORKDIR /opt

# Step 5: Build and install Leptonica & Tesseract from source.
# This process is the same as yours, but it relies on the apt-get dependencies above.
RUN \
    echo "--- Building Leptonica 1.82.0 ---" && \
    wget http://www.leptonica.org/source/leptonica-1.82.0.tar.gz && \
    tar -zxvf leptonica-1.82.0.tar.gz && \
    cd leptonica-1.82.0 && ./configure && make -j$(nproc) && make install && cd .. && \
    \
    echo "--- Building Tesseract 5.2.0 ---" && \
    wget https://github.com/tesseract-ocr/tesseract/archive/refs/tags/5.2.0.tar.gz -O tesseract-5.2.0.tar.gz && \
    tar -zxvf tesseract-5.2.0.tar.gz && \
    cd tesseract-5.2.0 && \
    ./autogen.sh && \
    export PKG_CONFIG_PATH=/usr/local/lib/pkgconfig && \
    ./configure && make -j$(nproc) && make install && ldconfig && cd ..

# Step 6: Download the English language data for Tesseract.
# This is your "FIX" step, correctly placed.
RUN mkdir -p /usr/local/share/tessdata/ && \
    wget https://github.com/tesseract-ocr/tessdata/raw/4.1.0/eng.traineddata -O /usr/local/share/tessdata/eng.traineddata

# Step 7: Clean up all build artifacts to keep the final image lean.
RUN rm -rf /opt/*

# Step 8: Set environment variables required by Tesseract and the system linker.
# This syntax safely appends to LD_LIBRARY_PATH if it's already set,
# avoiding the 'UndefinedVar' linter warning.
ENV TESSDATA_PREFIX=/usr/local/share/tessdata/
ENV LD_LIBRARY_PATH=/usr/local/lib${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}

# Step 9: Set the final working directory for your Lambda function code.
# /var/task is the default directory AWS Lambda uses.
WORKDIR /var/task

# Step 10: Copy your application files.
COPY requirements.txt .

# Step 11: Install Python dependencies
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir awslambdaric

# Step 12: Copy the rest of your application code into the container.
COPY . .

# Step 13: Set the CMD for the Lambda handler.
# This format explicitly calls the Python interpreter to run the AWS Lambda
# Runtime Interface Client (awslambdaric) and tells it where your handler is.
# This is the correct way to specify the handler in a custom container that
# doesn't have a built-in Lambda ENTRYPOINT script.
CMD [ "python", "-m", "awslambdaric", "app.lambda_handler" ]


# FROM public.ecr.aws/lambda/python:3.10

# # 1. Install all necessary dependencies in one go.
# # - 'poppler-utils' provides the tools for pdf2image.
# # - The rest are build-time tools for Tesseract.
# RUN yum update -y && \
#     yum groupinstall "Development Tools" -y && \
#     yum install -y \
#         poppler-utils \
#         wget \
#         tar \
#         libstdc++ \
#         autoconf \
#         automake \
#         libtool \
#         autoconf-archive \
#         pkg-config \
#         libjpeg-devel \
#         libpng-devel \
#         libtiff-devel \
#         zlib-devel

# # 2. Set a working directory for the entire build process.
# WORKDIR /opt

# # 3. Build and install Leptonica & Tesseract.
# RUN \
#     echo "--- Building Leptonica ---" && \
#     wget http://www.leptonica.org/source/leptonica-1.82.0.tar.gz && \
#     tar -zxvf leptonica-1.82.0.tar.gz && \
#     cd leptonica-1.82.0 && ./configure && make -j$(nproc) && make install && cd .. && \
#     \
#     echo "--- Building Tesseract ---" && \
#     wget https://github.com/tesseract-ocr/tesseract/archive/refs/tags/5.2.0.tar.gz -O tesseract-5.2.0.tar.gz && \
#     tar -zxvf tesseract-5.2.0.tar.gz && \
#     cd tesseract-5.2.0 && \
#     ./autogen.sh && \
#     export PKG_CONFIG_PATH=/usr/local/lib/pkgconfig && \
#     ./configure && make -j$(nproc) && make install && /sbin/ldconfig

# # 4. --- THIS IS THE FIX ---
# #    Download the English language data and place it in the TESSDATA directory.
# RUN mkdir -p /usr/local/share/tessdata/ && \
#     wget https://github.com/tesseract-ocr/tessdata/raw/4.1.0/eng.traineddata -O /usr/local/share/tessdata/eng.traineddata

# # 5. Clean up build artifacts to reduce image size.
# RUN rm -rf /opt/*

# # 6. Set environment variables for the Lambda runtime.
# ENV TESSDATA_PREFIX=/usr/local/share/tessdata/
# ENV LD_LIBRARY_PATH=/usr/local/lib:${LAMBDA_RUNTIME_DIR}/lib
# ENV PATH=/usr/local/bin:${LAMBDA_RUNTIME_DIR}/bin:${PATH}

# # 7. Copy application files and install Python dependencies.
# WORKDIR ${LAMBDA_TASK_ROOT}
# COPY requirements.txt .
# RUN python3.10 -m pip install --upgrade pip && \
#     python3.10 -m pip install -r requirements.txt

# RUN playwright install --with-deps chromium


# COPY . .

# # 8. Set the CMD for the Lambda handler.
# CMD ["app.lambda_handler"]