# ================================
# Constants
# ================================
ECR_BASE = 042585258896.dkr.ecr.ap-south-1.amazonaws.com/progpt/staging
DOCKER_BUILD_FLAGS = --no-cache --provenance=false

# ================================
# ECR Login
# ================================
ecr-login:
	aws ecr get-login-password --region ap-south-1 | docker login --username AWS --password-stdin $(ECR_BASE)

# ================================
# Build Commands
# ================================
build-crawler:
	cd Crawler_lambda && docker buildx build $(DOCKER_BUILD_FLAGS) \
		-f Dockerfile \
		-t $(ECR_BASE)/crawler-lambda:latest \
		.

build-preprocessing:
	cd Preprocessing_lambda && docker buildx build $(DOCKER_BUILD_FLAGS) \
		-f Dockerfile \
		-t $(ECR_BASE)/preprocessing-lambda:latest \
		.

build-embedding:
	cd Embedding_lambda && docker buildx build $(DOCKER_BUILD_FLAGS) \
		-f Dockerfile \
		-t $(ECR_BASE)/embedding-lambda:latest \
		.

# ================================
# Deploy (build + push) Commands
# ================================
deploy-crawler:
	cd Crawler_lambda && docker buildx build $(DOCKER_BUILD_FLAGS) --push \
		-f Dockerfile \
		-t $(ECR_BASE)/crawler-lambda:latest \
		.

deploy-preprocessing:
	cd Preprocessing_lambda && docker buildx build $(DOCKER_BUILD_FLAGS) --push \
		-f Dockerfile \
		-t $(ECR_BASE)/preprocessing-lambda:latest \
		.

deploy-embedding:
	cd Embedding_lambda && docker buildx build $(DOCKER_BUILD_FLAGS) --push \
		-f Dockerfile \
		-t $(ECR_BASE)/embedding-lambda:latest \
		.

# ================================
# Direct Deploy (skip local build, just push existing image tag)
# ================================
push-crawler:
	docker push $(ECR_BASE)/crawler-lambda:latest

push-preprocessing:
	docker push $(ECR_BASE)/preprocessing-lambda:latest

push-embedding:
	docker push $(ECR_BASE)/embedding-lambda:latest

# ================================
# Group Commands
# ================================
build-all: build-crawler build-preprocessing build-embedding

deploy-all: deploy-crawler deploy-preprocessing deploy-embedding

push-all: push-crawler push-preprocessing push-embedding
