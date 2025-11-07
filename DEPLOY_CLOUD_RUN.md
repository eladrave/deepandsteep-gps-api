# Deep & Steep API - Google Cloud Run Deployment Guide

This guide explains how to deploy the Deep & Steep GPS Track Analyzer API to Google Cloud Run.

## Prerequisites

1. **Google Cloud Account**: You need a Google Cloud account with billing enabled.
2. **Google Cloud CLI**: Install the `gcloud` CLI tool:
   ```bash
   # macOS
   brew install google-cloud-sdk
   
   # Or download from
   https://cloud.google.com/sdk/docs/install
   ```

3. **Docker**: Ensure Docker is installed and running on your machine.

4. **Project Setup**: Create a new Google Cloud project or use an existing one:
   ```bash
   gcloud projects create YOUR-PROJECT-ID
   gcloud config set project YOUR-PROJECT-ID
   ```

## Quick Deployment

The easiest way to deploy is using the provided deployment script:

```bash
cd deepandsteep
./deploy-to-cloudrun.sh YOUR-PROJECT-ID us-central1
```

This script will:
- Enable required Google Cloud APIs
- Build and push the Docker image to Artifact Registry
- Deploy the service to Cloud Run
- Test the health endpoint
- Optionally set up CI/CD with Cloud Build

## Manual Deployment Steps

If you prefer to deploy manually, follow these steps:

### 1. Enable Required APIs

```bash
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  --project YOUR-PROJECT-ID
```

### 2. Create Artifact Registry Repository

```bash
gcloud artifacts repositories create cloud-run-source-deploy \
  --repository-format=docker \
  --location=us-central1 \
  --description="Docker repository for Cloud Run"
```

### 3. Configure Docker Authentication

```bash
gcloud auth configure-docker us-central1-docker.pkg.dev
```

### 4. Build the Docker Image

```bash
docker build -t us-central1-docker.pkg.dev/YOUR-PROJECT-ID/cloud-run-source-deploy/deepandsteep-api:latest \
  -f Dockerfile.cloudrun .
```

### 5. Push to Artifact Registry

```bash
docker push us-central1-docker.pkg.dev/YOUR-PROJECT-ID/cloud-run-source-deploy/deepandsteep-api:latest
```

### 6. Deploy to Cloud Run

```bash
gcloud run deploy deepandsteep-api \
  --image us-central1-docker.pkg.dev/YOUR-PROJECT-ID/cloud-run-source-deploy/deepandsteep-api:latest \
  --region us-central1 \
  --platform managed \
  --allow-unauthenticated \
  --memory 2Gi \
  --cpu 2 \
  --timeout 300 \
  --concurrency 100 \
  --port 8000 \
  --env-vars-file .env.yaml
```

## Using Cloud Build for CI/CD

For automated deployments on code push:

### 1. Connect Your Repository

Connect your GitHub/GitLab repository to Cloud Build:
https://console.cloud.google.com/cloud-build/triggers/connect

### 2. Submit a Build

```bash
gcloud builds submit --config=cloudbuild.yaml \
  --substitutions=_REGION=us-central1
```

### 3. Create a Build Trigger (Optional)

```bash
gcloud builds triggers create github \
  --repo-name=YOUR-REPO-NAME \
  --repo-owner=YOUR-GITHUB-USERNAME \
  --branch-pattern=^main$ \
  --build-config=cloudbuild.yaml \
  --substitutions=_REGION=us-central1
```

## Configuration

### Environment Variables

Edit `.env.yaml` to customize environment variables:

```yaml
LOG_LEVEL: "INFO"           # Logging level
MAX_FILE_SIZE_MB: "50"      # Maximum upload file size
DEFAULT_UNITS: "metric"     # Default units (metric/imperial)
```

### Resource Allocation

Modify in `deploy-to-cloudrun.sh` or deployment command:

```bash
--memory 2Gi    # Memory allocation
--cpu 2         # CPU cores
--concurrency 100  # Max concurrent requests
```

### Scaling Configuration

For auto-scaling configuration:

```bash
gcloud run services update deepandsteep-api \
  --min-instances=1 \
  --max-instances=100 \
  --region=us-central1
```

## Accessing the Deployed Service

After deployment, you'll receive a service URL like:
```
https://deepandsteep-api-xxxxx-uc.a.run.app
```

Test the API:
```bash
# Health check
curl https://deepandsteep-api-xxxxx-uc.a.run.app/health

# API documentation
open https://deepandsteep-api-xxxxx-uc.a.run.app/docs

# Upload and analyze a track
curl -X POST https://deepandsteep-api-xxxxx-uc.a.run.app/analyze \
  -F "file=@sample.csv" \
  -F "units=metric"
```

## Updating the Frontend

Update your frontend application to use the Cloud Run API URL:

```typescript
// In src/services/api.ts
const API_BASE_URL = 'https://deepandsteep-api-xxxxx-uc.a.run.app';
```

## Monitoring and Logging

### View Logs

```bash
gcloud run services logs read deepandsteep-api --region=us-central1
```

### View Metrics

Visit the Cloud Console:
https://console.cloud.google.com/run/detail/us-central1/deepandsteep-api/metrics

## Cost Optimization

Cloud Run charges for:
- CPU and memory allocation while handling requests
- Number of requests
- Egress bandwidth

To minimize costs:

1. **Set minimum instances to 0** (default) for scale-to-zero
2. **Use appropriate CPU/memory** allocation
3. **Enable CPU throttling** when idle:
   ```bash
   gcloud run services update deepandsteep-api \
     --cpu-throttling \
     --region=us-central1
   ```

## Security Considerations

### 1. Authentication (Optional)

To require authentication:

```bash
gcloud run services update deepandsteep-api \
  --no-allow-unauthenticated \
  --region=us-central1
```

### 2. Custom Domain

Add a custom domain:

```bash
gcloud run domain-mappings create \
  --service=deepandsteep-api \
  --domain=api.yourdomain.com \
  --region=us-central1
```

### 3. CORS Configuration

Update CORS settings in `.env.yaml`:

```yaml
CORS_ORIGINS: "https://your-frontend-domain.com"
```

## Troubleshooting

### Build Failures

Check Cloud Build logs:
```bash
gcloud builds list --limit=5
gcloud builds log BUILD-ID
```

### Runtime Errors

Check Cloud Run logs:
```bash
gcloud run services logs read deepandsteep-api \
  --region=us-central1 \
  --limit=50
```

### Memory Issues

Increase memory allocation:
```bash
gcloud run services update deepandsteep-api \
  --memory=4Gi \
  --region=us-central1
```

## Clean Up

To avoid charges, delete resources when no longer needed:

```bash
# Delete Cloud Run service
gcloud run services delete deepandsteep-api --region=us-central1

# Delete Artifact Registry images
gcloud artifacts docker images delete \
  us-central1-docker.pkg.dev/YOUR-PROJECT-ID/cloud-run-source-deploy/deepandsteep-api

# Delete the repository (if desired)
gcloud artifacts repositories delete cloud-run-source-deploy \
  --location=us-central1
```

## Support

For issues or questions:
1. Check Cloud Run documentation: https://cloud.google.com/run/docs
2. View service logs for error messages
3. Ensure all prerequisites are met
4. Verify billing is enabled for your project