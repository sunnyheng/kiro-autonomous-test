#!/bin/bash
# Setup script for AWS IoT Backend development environment

set -e

echo "=========================================="
echo "AWS IoT Backend Environment Setup"
echo "=========================================="
echo ""

# Check prerequisites
echo "Checking prerequisites..."

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "Error: Python 3 is not installed"
    exit 1
fi
PYTHON_VERSION=$(python3 --version | awk '{print $2}')
echo "✓ Python ${PYTHON_VERSION} found"

# Check pip
if ! command -v pip3 &> /dev/null; then
    echo "Error: pip3 is not installed"
    exit 1
fi
echo "✓ pip3 found"

# Check AWS CLI
if ! command -v aws &> /dev/null; then
    echo "Error: AWS CLI is not installed"
    echo "Install from: https://aws.amazon.com/cli/"
    exit 1
fi
AWS_VERSION=$(aws --version | awk '{print $1}')
echo "✓ ${AWS_VERSION} found"

# Check AWS credentials
if ! aws sts get-caller-identity &> /dev/null; then
    echo "Error: AWS credentials not configured"
    echo "Run: aws configure"
    exit 1
fi
AWS_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
echo "✓ AWS credentials configured (Account: ${AWS_ACCOUNT})"

echo ""
echo "Prerequisites check complete!"
echo ""

# Create virtual environment
echo "Creating Python virtual environment..."
if [ -d "venv" ]; then
    echo "Virtual environment already exists, skipping..."
else
    python3 -m venv venv
    echo "✓ Virtual environment created"
fi

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Install Lambda dependencies
echo ""
echo "Installing Lambda dependencies..."
pip install -r lambda-functions/iot-message-processor/requirements.txt --quiet
echo "✓ Lambda dependencies installed"

# Install test dependencies
echo "Installing test dependencies..."
pip install -r test-scripts/requirements.txt --quiet
echo "✓ Test dependencies installed"

# Create certificates directory
echo ""
echo "Creating certificates directory..."
mkdir -p certs
echo "✓ Certificates directory created"

# Download AWS root CA
echo "Downloading AWS IoT root CA certificate..."
if [ -f "certs/AmazonRootCA1.pem" ]; then
    echo "Root CA already exists, skipping..."
else
    curl -s -o certs/AmazonRootCA1.pem https://www.amazontrust.com/repository/AmazonRootCA1.pem
    echo "✓ Root CA downloaded"
fi

# Set environment variables
echo ""
echo "Setting up environment variables..."

# Check if .env exists
if [ -f ".env" ]; then
    echo ".env file already exists, loading..."
    source .env
else
    echo "Creating .env file..."
    cat > .env <<EOF
# AWS Configuration
export PROJECT_NAME=iot-backend
export ENVIRONMENT=dev
export AWS_REGION=us-east-1

# Generated values (will be populated after deployment)
export AWS_ACCOUNT_ID=${AWS_ACCOUNT}
export IOT_ENDPOINT=""
export S3_BUCKET_NAME=""
export LAMBDA_FUNCTION_NAME=""
EOF
    echo "✓ .env file created"
    echo "  Edit .env file to customize configuration"
fi

# Create logs directory
echo ""
echo "Creating logs directory..."
mkdir -p logs
echo "✓ Logs directory created"

# Summary
echo ""
echo "=========================================="
echo "Setup Complete!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "  1. Activate virtual environment: source venv/bin/activate"
echo "  2. Review configuration: cat .env"
echo "  3. Deploy infrastructure: cd infrastructure && aws cloudformation create-stack ..."
echo "  4. See docs/DEPLOYMENT.md for detailed instructions"
echo ""
echo "Quick deployment:"
echo "  source .env"
echo "  cd infrastructure"
echo "  aws cloudformation create-stack \\"
echo "    --stack-name \${PROJECT_NAME}-\${ENVIRONMENT} \\"
echo "    --template-body file://cloudformation-template.yaml \\"
echo "    --parameters \\"
echo "      ParameterKey=ProjectName,ParameterValue=\${PROJECT_NAME} \\"
echo "      ParameterKey=Environment,ParameterValue=\${ENVIRONMENT} \\"
echo "    --capabilities CAPABILITY_NAMED_IAM"
echo ""
