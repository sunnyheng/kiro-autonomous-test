#!/bin/bash
# Lambda deployment script for IoT Message Processor

set -e

echo "Starting Lambda deployment..."

# Get environment variables
PROJECT_NAME=${PROJECT_NAME:-iot-backend}
ENVIRONMENT=${ENVIRONMENT:-dev}
AWS_REGION=${AWS_REGION:-us-east-1}

echo "Configuration:"
echo "  Project: ${PROJECT_NAME}"
echo "  Environment: ${ENVIRONMENT}"
echo "  Region: ${AWS_REGION}"

# Get Lambda function name from CloudFormation
echo "Getting Lambda function name..."
LAMBDA_FUNCTION_NAME=$(aws cloudformation describe-stacks \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --query 'Stacks[0].Outputs[?OutputKey==`LambdaFunctionArn`].OutputValue' \
  --output text \
  --region ${AWS_REGION} | awk -F: '{print $NF}')

if [ -z "$LAMBDA_FUNCTION_NAME" ]; then
  echo "Error: Could not get Lambda function name from CloudFormation stack"
  echo "Make sure the stack ${PROJECT_NAME}-${ENVIRONMENT} exists"
  exit 1
fi

echo "Lambda function: ${LAMBDA_FUNCTION_NAME}"

# Clean up old package
echo "Cleaning up old deployment package..."
rm -rf package lambda-deployment.zip

# Create package directory
echo "Creating deployment package..."
mkdir -p package

# Install dependencies
echo "Installing dependencies..."
pip install -r requirements.txt -t package/ --quiet

# Copy Lambda code
echo "Copying Lambda code..."
cp lambda_handler.py package/
cp cloud_operation.py package/

# Copy models and utils
echo "Copying models and utils..."
cp -r ../../models package/
cp -r ../../utils package/
cp -r ../../config package/

# Create ZIP file
echo "Creating ZIP file..."
cd package
zip -r ../lambda-deployment.zip . -q
cd ..

# Get ZIP size
ZIP_SIZE=$(du -h lambda-deployment.zip | cut -f1)
echo "Deployment package size: ${ZIP_SIZE}"

# Deploy to Lambda
echo "Deploying to Lambda..."
aws lambda update-function-code \
  --function-name ${LAMBDA_FUNCTION_NAME} \
  --zip-file fileb://lambda-deployment.zip \
  --region ${AWS_REGION} \
  --output json > /dev/null

echo "Waiting for update to complete..."
aws lambda wait function-updated \
  --function-name ${LAMBDA_FUNCTION_NAME} \
  --region ${AWS_REGION}

# Get function info
echo "Getting function information..."
FUNCTION_INFO=$(aws lambda get-function-configuration \
  --function-name ${LAMBDA_FUNCTION_NAME} \
  --region ${AWS_REGION})

RUNTIME=$(echo $FUNCTION_INFO | jq -r '.Runtime')
LAST_MODIFIED=$(echo $FUNCTION_INFO | jq -r '.LastModified')

echo ""
echo "✓ Deployment successful!"
echo "  Function: ${LAMBDA_FUNCTION_NAME}"
echo "  Runtime: ${RUNTIME}"
echo "  Last Modified: ${LAST_MODIFIED}"
echo "  Package Size: ${ZIP_SIZE}"
echo ""

# Clean up
echo "Cleaning up..."
rm -rf package

echo "Done!"
