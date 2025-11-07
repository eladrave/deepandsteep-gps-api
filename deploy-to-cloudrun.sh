#!/bin/bash

# Deep & Steep API - Google Cloud Run Deployment Script
# Usage: ./deploy-to-cloudrun.sh [PROJECT_ID] [REGION]

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Default values
DEFAULT_REGION="us-central1"
SERVICE_NAME="deepandsteep-api"
DOCKERFILE="Dockerfile.cloudrun"

# Function to print colored output
print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

# Check if gcloud is installed
if ! command -v gcloud &> /dev/null; then
    print_error "gcloud CLI is not installed. Please install it first."
    echo "Visit: https://cloud.google.com/sdk/docs/install"
    exit 1
fi

# Get or set PROJECT_ID
if [ -z "$1" ]; then
    PROJECT_ID=$(gcloud config get-value project 2>/dev/null)
    if [ -z "$PROJECT_ID" ]; then
        print_error "No project ID provided and no default project set."
        echo "Usage: $0 [PROJECT_ID] [REGION]"
        exit 1
    fi
    print_warning "Using current project: $PROJECT_ID"
else
    PROJECT_ID=$1
fi

# Get or set REGION
REGION=${2:-$DEFAULT_REGION}

print_status "Starting deployment of Deep & Steep API to Google Cloud Run"
print_status "Project: $PROJECT_ID"
print_status "Region: $REGION"
print_status "Service: $SERVICE_NAME"

# Set the project
print_status "Setting project..."
gcloud config set project $PROJECT_ID

# Enable required APIs
print_status "Enabling required Google Cloud APIs..."
gcloud services enable run.googleapis.com \
    cloudbuild.googleapis.com \
    containerregistry.googleapis.com \
    artifactregistry.googleapis.com \
    --project $PROJECT_ID

# Create Artifact Registry repository if it doesn't exist
print_status "Setting up Artifact Registry..."
if ! gcloud artifacts repositories describe cloud-run-source-deploy --location=$REGION &>/dev/null; then
    gcloud artifacts repositories create cloud-run-source-deploy \
        --repository-format=docker \
        --location=$REGION \
        --description="Docker repository for Cloud Run deployments"
fi

# Configure Docker authentication
print_status "Configuring Docker authentication..."
gcloud auth configure-docker ${REGION}-docker.pkg.dev

# Build the Docker image
IMAGE_URL="${REGION}-docker.pkg.dev/${PROJECT_ID}/cloud-run-source-deploy/${SERVICE_NAME}:latest"
print_status "Building Docker image..."
docker build -t $IMAGE_URL -f $DOCKERFILE .

# Push the image to Artifact Registry
print_status "Pushing image to Artifact Registry..."
docker push $IMAGE_URL

# Deploy to Cloud Run
print_status "Deploying to Cloud Run..."
gcloud run deploy $SERVICE_NAME \
    --image $IMAGE_URL \
    --region $REGION \
    --platform managed \
    --allow-unauthenticated \
    --memory 2Gi \
    --cpu 2 \
    --timeout 300 \
    --concurrency 100 \
    --port 8000 \
    --set-env-vars "PYTHONUNBUFFERED=1,LOG_LEVEL=INFO" \
    --project $PROJECT_ID

# Get the service URL
SERVICE_URL=$(gcloud run services describe $SERVICE_NAME \
    --region $REGION \
    --platform managed \
    --format 'value(status.url)' \
    --project $PROJECT_ID)

print_status "Deployment complete!"
echo ""
echo "=========================================="
echo -e "${GREEN}Service deployed successfully!${NC}"
echo "Service URL: $SERVICE_URL"
echo "Health endpoint: ${SERVICE_URL}/health"
echo "API documentation: ${SERVICE_URL}/docs"
echo "=========================================="

# Test the health endpoint
print_status "Testing health endpoint..."
if curl -f "${SERVICE_URL}/health" &>/dev/null; then
    print_status "Health check passed! API is running."
else
    print_warning "Health check failed. The service might still be starting up."
    echo "Try checking manually: curl ${SERVICE_URL}/health"
fi

# Optional: Set up Cloud Build trigger for CI/CD
echo ""
read -p "Do you want to set up automated CI/CD with Cloud Build? (y/n) " -n 1 -r
echo ""
if [[ $REPLY =~ ^[Yy]$ ]]; then
    print_status "Setting up Cloud Build trigger..."
    
    # Check if source repository is connected
    print_warning "Make sure your GitHub/GitLab repository is connected to Cloud Build."
    echo "Visit: https://console.cloud.google.com/cloud-build/triggers/connect"
    echo ""
    
    read -p "Enter your repository name (e.g., github_username_reponame): " REPO_NAME
    read -p "Enter the branch to trigger builds (default: main): " BRANCH_NAME
    BRANCH_NAME=${BRANCH_NAME:-main}
    
    gcloud builds triggers create cloud-source-repositories \
        --repo=$REPO_NAME \
        --branch-pattern="^${BRANCH_NAME}$" \
        --build-config=cloudbuild.yaml \
        --description="Deploy Deep & Steep API to Cloud Run on push to ${BRANCH_NAME}" \
        --substitutions="_REGION=${REGION}"
    
    print_status "Cloud Build trigger created successfully!"
fi

echo ""
print_status "Deployment script completed!"