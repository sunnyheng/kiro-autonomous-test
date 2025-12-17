# Deployment Guide

## Prerequisites

### Tools Required
- AWS CLI v2.x or later
- Python 3.11 or later
- AWS SAM CLI (optional, for local testing)
- Git

### AWS Account Requirements
- Active AWS account with appropriate permissions
- IAM user or role with permissions for:
  - IoT Core
  - Lambda
  - S3
  - DynamoDB
  - CloudFormation
  - IAM
  - CloudWatch Logs

### Permissions Setup

Create an IAM policy with these permissions:
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "iot:*",
        "lambda:*",
        "s3:*",
        "dynamodb:*",
        "cloudformation:*",
        "iam:CreateRole",
        "iam:AttachRolePolicy",
        "iam:PassRole",
        "logs:*"
      ],
      "Resource": "*"
    }
  ]
}
```

## Deployment Steps

### 1. Clone Repository

```bash
git clone https://github.com/sunnyheng/kiro-autonomous-test.git
cd kiro-autonomous-test
```

### 2. Configure AWS CLI

```bash
aws configure
# Enter your AWS Access Key ID
# Enter your AWS Secret Access Key
# Enter your default region (e.g., us-east-1)
# Enter output format (json)
```

### 3. Set Environment Variables

```bash
# Edit these values for your environment
export PROJECT_NAME=iot-backend
export ENVIRONMENT=dev
export AWS_REGION=us-east-1
export AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
```

### 4. Deploy Infrastructure with CloudFormation

```bash
# Navigate to infrastructure directory
cd infrastructure

# Validate CloudFormation template
aws cloudformation validate-template \
  --template-body file://cloudformation-template.yaml

# Create CloudFormation stack
aws cloudformation create-stack \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --template-body file://cloudformation-template.yaml \
  --parameters \
    ParameterKey=ProjectName,ParameterValue=${PROJECT_NAME} \
    ParameterKey=Environment,ParameterValue=${ENVIRONMENT} \
  --capabilities CAPABILITY_NAMED_IAM \
  --region ${AWS_REGION}

# Wait for stack creation to complete (this may take 5-10 minutes)
aws cloudformation wait stack-create-complete \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --region ${AWS_REGION}

# Get stack outputs
aws cloudformation describe-stacks \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --region ${AWS_REGION} \
  --query 'Stacks[0].Outputs'
```

### 5. Package Lambda Function

```bash
cd ../lambda-functions/iot-message-processor

# Create deployment package
mkdir -p package
pip install -r requirements.txt -t package/

# Copy Lambda code and dependencies
cp -r ../../models package/
cp -r ../../utils package/
cp lambda_handler.py package/
cp cloud_operation.py package/

# Create ZIP file
cd package
zip -r ../lambda-deployment.zip .
cd ..
```

### 6. Deploy Lambda Function

```bash
# Get Lambda function name from CloudFormation output
LAMBDA_FUNCTION_NAME=$(aws cloudformation describe-stacks \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --query 'Stacks[0].Outputs[?OutputKey==`LambdaFunctionArn`].OutputValue' \
  --output text | awk -F: '{print $NF}')

# Update Lambda function code
aws lambda update-function-code \
  --function-name ${LAMBDA_FUNCTION_NAME} \
  --zip-file fileb://lambda-deployment.zip \
  --region ${AWS_REGION}

# Wait for update to complete
aws lambda wait function-updated \
  --function-name ${LAMBDA_FUNCTION_NAME} \
  --region ${AWS_REGION}

echo "Lambda function deployed successfully"
```

### 7. Create IoT Devices

```bash
# Get IoT endpoint
IOT_ENDPOINT=$(aws iot describe-endpoint \
  --endpoint-type iot:Data-ATS \
  --region ${AWS_REGION} \
  --query 'endpointAddress' \
  --output text)

echo "IoT Endpoint: ${IOT_ENDPOINT}"

# Create device certificates directory
mkdir -p ../../certs
cd ../../certs

# Download root CA certificate
curl -o AmazonRootCA1.pem https://www.amazontrust.com/repository/AmazonRootCA1.pem

# Create a device (example: car)
DEVICE_NAME="car"

# Create keys and certificate
aws iot create-keys-and-certificate \
  --set-as-active \
  --certificate-pem-outfile ${DEVICE_NAME}-certificate.pem.crt \
  --public-key-outfile ${DEVICE_NAME}-public.pem.key \
  --private-key-outfile ${DEVICE_NAME}-private.pem.key \
  --region ${AWS_REGION} > ${DEVICE_NAME}-cert-output.json

# Get certificate ARN
CERT_ARN=$(cat ${DEVICE_NAME}-cert-output.json | jq -r '.certificateArn')

# Create IoT Thing
aws iot create-thing \
  --thing-name ${DEVICE_NAME} \
  --region ${AWS_REGION}

# Create IoT Policy
cat > ${DEVICE_NAME}-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "iot:Connect"
      ],
      "Resource": "arn:aws:iot:${AWS_REGION}:${AWS_ACCOUNT_ID}:client/${DEVICE_NAME}"
    },
    {
      "Effect": "Allow",
      "Action": [
        "iot:Publish"
      ],
      "Resource": "arn:aws:iot:${AWS_REGION}:${AWS_ACCOUNT_ID}:topic/device/${DEVICE_NAME}/data"
    },
    {
      "Effect": "Allow",
      "Action": [
        "iot:Subscribe"
      ],
      "Resource": "arn:aws:iot:${AWS_REGION}:${AWS_ACCOUNT_ID}:topicfilter/device/${DEVICE_NAME}/commands"
    },
    {
      "Effect": "Allow",
      "Action": [
        "iot:Receive"
      ],
      "Resource": "arn:aws:iot:${AWS_REGION}:${AWS_ACCOUNT_ID}:topic/device/${DEVICE_NAME}/commands"
    },
    {
      "Effect": "Allow",
      "Action": [
        "iot:GetThingShadow",
        "iot:UpdateThingShadow"
      ],
      "Resource": "arn:aws:iot:${AWS_REGION}:${AWS_ACCOUNT_ID}:thing/${DEVICE_NAME}"
    }
  ]
}
EOF

# Create policy
aws iot create-policy \
  --policy-name ${DEVICE_NAME}-policy \
  --policy-document file://${DEVICE_NAME}-policy.json \
  --region ${AWS_REGION}

# Attach policy to certificate
aws iot attach-policy \
  --policy-name ${DEVICE_NAME}-policy \
  --target ${CERT_ARN} \
  --region ${AWS_REGION}

# Attach certificate to thing
aws iot attach-thing-principal \
  --thing-name ${DEVICE_NAME} \
  --principal ${CERT_ARN} \
  --region ${AWS_REGION}

echo "Device ${DEVICE_NAME} created successfully"

# Repeat for phone device
# Just change DEVICE_NAME="phone" and run the same commands
```

### 8. Initialize DynamoDB Data

```bash
cd ..

# Create sample user record
cat > sample-user.json <<EOF
{
  "user_id": {"S": "user123"},
  "car": {"L": [{"S": "car"}]},
  "phone": {"L": [{"S": "phone"}]}
}
EOF

# Get table name from CloudFormation
USER_TABLE=$(aws cloudformation describe-stacks \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --query 'Stacks[0].Outputs[?OutputKey==`UserTableName`].OutputValue' \
  --output text)

# Insert user record
aws dynamodb put-item \
  --table-name ${USER_TABLE} \
  --item file://sample-user.json \
  --region ${AWS_REGION}

echo "Sample user data initialized"
```

### 9. Upload Sample Scenario to S3

```bash
# Get S3 bucket name
S3_BUCKET=$(aws cloudformation describe-stacks \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --query 'Stacks[0].Outputs[?OutputKey==`S3BucketName`].OutputValue' \
  --output text)

# Create sample scenario
cat > sample-scenario.json <<EOF
{
  "id": 1001,
  "name": "Sample User Scenario",
  "description": "This is a sample scenario",
  "data": "scenario data here"
}
EOF

# Upload to S3
aws s3 cp sample-scenario.json \
  s3://${S3_BUCKET}/scenario-user/1001 \
  --region ${AWS_REGION}

echo "Sample scenario uploaded to S3"
```

### 10. Verify Deployment

```bash
# Check Lambda function
aws lambda get-function \
  --function-name ${LAMBDA_FUNCTION_NAME} \
  --region ${AWS_REGION}

# Check IoT Rule
IOT_RULE=$(aws cloudformation describe-stacks \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --query 'Stacks[0].Outputs[?OutputKey==`IoTTopicRuleName`].OutputValue' \
  --output text)

aws iot get-topic-rule \
  --rule-name ${IOT_RULE} \
  --region ${AWS_REGION}

# List IoT Things
aws iot list-things --region ${AWS_REGION}

# Check S3 bucket
aws s3 ls s3://${S3_BUCKET}/ --recursive --region ${AWS_REGION}

# Check DynamoDB tables
aws dynamodb list-tables --region ${AWS_REGION}
```

## Testing the Deployment

### 1. Install Test Dependencies

```bash
cd test-scripts
pip install -r requirements.txt
```

### 2. Run Device Simulator

```bash
# Test SYNC operation
python device_simulator.py \
  --device-id car \
  --device-type CAR \
  --user-id user123 \
  --endpoint ${IOT_ENDPOINT} \
  --cert ../certs/car-certificate.pem.crt \
  --key ../certs/car-private.pem.key \
  --ca ../certs/AmazonRootCA1.pem \
  --operation sync
```

### 3. Monitor Logs

```bash
# Watch Lambda logs
aws logs tail /aws/lambda/${LAMBDA_FUNCTION_NAME} \
  --follow \
  --region ${AWS_REGION}

# Watch IoT Rule logs
aws logs tail /aws/iot/rules/${PROJECT_NAME}-${ENVIRONMENT} \
  --follow \
  --region ${AWS_REGION}
```

## Updating the Deployment

### Update Lambda Function

```bash
cd lambda-functions/iot-message-processor

# Make code changes...

# Rebuild package
rm -rf package lambda-deployment.zip
mkdir package
pip install -r requirements.txt -t package/
cp -r ../../models package/
cp -r ../../utils package/
cp lambda_handler.py package/
cp cloud_operation.py package/
cd package
zip -r ../lambda-deployment.zip .
cd ..

# Deploy update
aws lambda update-function-code \
  --function-name ${LAMBDA_FUNCTION_NAME} \
  --zip-file fileb://lambda-deployment.zip \
  --region ${AWS_REGION}
```

### Update Infrastructure

```bash
cd infrastructure

# Update CloudFormation template...

# Update stack
aws cloudformation update-stack \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --template-body file://cloudformation-template.yaml \
  --parameters \
    ParameterKey=ProjectName,ParameterValue=${PROJECT_NAME} \
    ParameterKey=Environment,ParameterValue=${ENVIRONMENT} \
  --capabilities CAPABILITY_NAMED_IAM \
  --region ${AWS_REGION}

# Wait for update
aws cloudformation wait stack-update-complete \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --region ${AWS_REGION}
```

## Rollback Procedures

### Rollback Lambda Function

```bash
# List versions
aws lambda list-versions-by-function \
  --function-name ${LAMBDA_FUNCTION_NAME} \
  --region ${AWS_REGION}

# Update to previous version
aws lambda update-function-configuration \
  --function-name ${LAMBDA_FUNCTION_NAME} \
  --environment Variables={VERSION=previous} \
  --region ${AWS_REGION}
```

### Rollback CloudFormation Stack

```bash
# Cancel update in progress
aws cloudformation cancel-update-stack \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --region ${AWS_REGION}
```

## Cleanup (Tear Down)

```bash
# Delete CloudFormation stack
aws cloudformation delete-stack \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --region ${AWS_REGION}

# Wait for deletion
aws cloudformation wait stack-delete-complete \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --region ${AWS_REGION}

# Delete IoT devices and policies
aws iot detach-thing-principal \
  --thing-name car \
  --principal ${CERT_ARN} \
  --region ${AWS_REGION}

aws iot detach-policy \
  --policy-name car-policy \
  --target ${CERT_ARN} \
  --region ${AWS_REGION}

aws iot update-certificate \
  --certificate-id ${CERT_ID} \
  --new-status INACTIVE \
  --region ${AWS_REGION}

aws iot delete-certificate \
  --certificate-id ${CERT_ID} \
  --force-delete \
  --region ${AWS_REGION}

aws iot delete-thing \
  --thing-name car \
  --region ${AWS_REGION}

aws iot delete-policy \
  --policy-name car-policy \
  --region ${AWS_REGION}

# Empty and delete S3 bucket (if not deleted by CloudFormation)
aws s3 rm s3://${S3_BUCKET} --recursive --region ${AWS_REGION}
aws s3 rb s3://${S3_BUCKET} --region ${AWS_REGION}

echo "Cleanup complete"
```

## Troubleshooting

### Lambda Function Issues

**Problem**: Lambda function timing out
- **Solution**: Increase timeout in CloudFormation template (max 900 seconds)

**Problem**: Lambda cannot access DynamoDB
- **Solution**: Verify IAM role has correct permissions

### IoT Connection Issues

**Problem**: Device cannot connect
- **Solution**: Verify certificate is active and policy attached

**Problem**: Messages not received by Lambda
- **Solution**: Check IoT Rule is enabled and SQL query matches topic

### S3 Issues

**Problem**: Cannot upload to S3
- **Solution**: Verify bucket exists and Lambda has permissions

### DynamoDB Issues

**Problem**: Throttling errors
- **Solution**: Switch to provisioned capacity or increase on-demand limits

## Production Considerations

### Security Hardening
1. Enable AWS CloudTrail for audit logging
2. Use VPC endpoints for Lambda
3. Implement certificate rotation schedule
4. Enable AWS Config for compliance checking
5. Use AWS Secrets Manager for sensitive data

### Performance Optimization
1. Increase Lambda memory for faster execution
2. Enable DynamoDB auto-scaling if using provisioned capacity
3. Use S3 Transfer Acceleration for faster uploads
4. Implement connection pooling in Lambda

### High Availability
1. Deploy across multiple availability zones (automatic for managed services)
2. Set up cross-region replication for S3
3. Enable DynamoDB global tables for multi-region
4. Use Route 53 health checks for failover

### Monitoring Setup
1. Create CloudWatch dashboards
2. Set up SNS topics for alarms
3. Configure X-Ray for distributed tracing
4. Enable VPC Flow Logs if using VPC

### Cost Management
1. Set up billing alerts
2. Use AWS Cost Explorer to analyze spending
3. Implement S3 lifecycle policies
4. Review and optimize Lambda memory settings
5. Use Reserved Capacity for DynamoDB if usage is predictable
